"""Plan first. The default test never opens a motor command channel."""
import json
import copy
from array import array
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from lifecycle_msgs.srv import ChangeState
from nav2_msgs.action import ComputePathToPose, FollowPath
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.action import ActionClient
from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy
from sensor_msgs.msg import Imu, LaserScan
from std_msgs.msg import Float32
from std_srvs.srv import SetBool, Trigger
from tf2_ros import Buffer, TransformListener

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from chassis.r550_ground import check, clearance
from mapping import choose, next_command, save_grid
from top_scan import distances, feedback_window

now = time.monotonic
mode, folder, topic = sys.argv[1:4]
rclpy.init(args=[])
n = rclpy.create_node('case6_probe')
tf = Buffer()
listener = TransformListener(tf, n)
samples = {}
last = {}
report = dict(mode=mode, samples=samples)
qmap = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def subscribe(key, cls, path, extract, qos=10):
    samples[key] = []
    def receive(m):
        last[key] = m
        stamp = m.header.stamp if hasattr(m, 'header') else None
        age = time.time()-stamp.sec-stamp.nanosec*1e-9 if stamp else 0.
        samples[key].append([now(), age, *extract(m)])
    n.create_subscription(cls, path, receive, qos)


def odom(m):
    p = m.pose.pose
    return [p.position.x, p.position.y, 2*math.atan2(p.orientation.z,p.orientation.w),
            m.twist.twist.linear.x, m.twist.twist.angular.z]


for key in ('odom','odom_combined'):
    subscribe(key, Odometry, '/'+key, odom)
imu_pub = n.create_publisher(Imu, '/nav_imu', 5)
inspected = mode in ('explore','explore-preview','lite-preview') and os.getenv('R550_INSPECTED_POSTS')=='1'
if inspected:
    from echo_model import filtered_scan, load_profile
    profile = load_profile()
    report['filter'] = dict(frames=0, masked=0)
top = os.getenv('R550_TOP_SCAN')=='1'
if top:
    check(not inspected,'conflicting laser profiles')
    report['top_scan'] = dict(x=.121,y=0.,z=.22,yaw=0.,masked=0)
scan_pub = None if top else n.create_publisher(LaserScan, '/scan_filtered' if inspected else '/nav_scan', 5)
slam_pub = None
align_slam = top and os.getenv('R550_PERSISTENT')=='1'
from collections import deque
pending_scans = deque(maxlen=4)


def publish_aligned():
    while pending_scans:
        scan = pending_scans[0]
        stamp = rclpy.time.Time.from_msg(scan.header.stamp)
        age = time.time()-stamp.nanoseconds*1e-9
        if not 0 <= age < .2:
            pending_scans.popleft()
            report['aligned']['expired'] += 1
            continue
        if not tf.can_transform('odom_combined',scan.header.frame_id,stamp):
            return
        slam_pub.publish(pending_scans.popleft())
        report['aligned']['sent'] += 1
        report['aligned']['max_age'] = max(report['aligned']['max_age'],age)


if mode in ('explore','explore-preview','lite-preview'):
    from scan_gate import ScanGate
    # Aligned scans already have a bounded queue and SLAM controls graph
    # insertion. Callback jitter must not discard consecutive laser frames.
    gate = None if align_slam else ScanGate(.17)
    slam_pub = n.create_publisher(LaserScan, '/explore_scan', 5)
    if align_slam:
        report['aligned'] = dict(sent=0,expired=0,replaced=0,max_age=0.)
        n.create_timer(.02,publish_aligned)


def corrected(m):
    raw = m.angular_velocity.z
    if 'bias' in report:
        m.angular_velocity.z -= report['bias']
        m.angular_velocity_covariance[8] = .0001
        imu_pub.publish(m)
    return [raw]


subscribe('imu', Imu, '/imu/data_raw', corrected, qos_profile_sensor_data)
subscribe('v', Float32, '/PowerVoltage', lambda m: [m.data])
if os.getenv('R550_TRACK'):
    samples['cmd'] = []
    def candidate(m):
        check(not any((m.linear.y,m.linear.z,m.angular.x,m.angular.y)),'unsupported velocity axes')
        # Humble's Twist has no header. This is the callback receipt time.
        samples['cmd'].append([now(),0.,m.linear.x,m.angular.z])
    n.create_subscription(Twist,'/nav_candidate',candidate,10)
else:
    subscribe('cmd', Twist, '/nav_candidate', lambda m: [m.linear.x, m.angular.z])
for key in ('map','local_costmap/costmap','global_costmap/costmap'):
    subscribe(key, OccupancyGrid, '/'+key, lambda m: [m.info.width,m.info.height], qmap)


raw_scans = []
preview_scans = []


def space(m):
    raw_scans.append(np.asarray(m.ranges).copy())
    if mode=='explore-preview' and len(preview_scans)<400:
        preview_scans.append(raw_scans[-1])
    del raw_scans[:-9]
    angles = m.angle_min + np.arange(len(m.ranges))*m.angle_increment
    # Mapping and costmaps share a copy. Guards retain the original /scan.
    front = m if top else copy.copy(m)
    if top:
        report['top_scan'].update(minimum=m.range_min,maximum=m.range_max,
                                  angle_min=m.angle_min,increment=m.angle_increment)
    elif inspected:
        ranges, masked = filtered_scan(raw_scans,angles,profile)
        # LaserScan accepts native float arrays directly. Avoid per-element
        # Python conversion and validation on the same executor as the IMU.
        buffer = array('f')
        buffer.frombytes(ranges.tobytes())
        front.ranges = buffer
        report['filter']['frames'] += 1
        report['filter']['masked'] += masked
    else:
        indices = np.flatnonzero(abs(angles) <= math.radians(78))
        i,j = int(indices[0]),int(indices[-1])
        front.angle_min, front.angle_max = float(angles[i]),float(angles[j])
        front.ranges = m.ranges[i:j+1]
        front.intensities = m.intensities[i:j+1]
    if scan_pub:
        scan_pub.publish(front)
    if slam_pub is not None and samples['odom_combined']:
        fused = samples['odom_combined'][-1]
        if now()-fused[0]+fused[1] < .2 and (gate is None or gate.accept(fused[2:5],'map' in last,now())):
            if align_slam:
                # Wait only on the SLAM copy. Never block the raw scan guard.
                if len(pending_scans) == pending_scans.maxlen:
                    report['aligned']['replaced'] += 1
                pending_scans.append(front)
            else:
                slam_pub.publish(front)
    try:
        if top:
            return list(distances(raw_scans[-1],angles,m.range_min,m.range_max))
        return [clearance([m.ranges],angles,False)]
    except RuntimeError:
        return [0.,0.] if top else [0.]


subscribe('scan', LaserScan, '/scan', space, qos_profile_sensor_data)


def spin(sec, until=lambda: False):
    end = now()+sec
    while now() < end and not until():
        rclpy.spin_once(n, timeout_sec=.005)


def wait(f, sec=5.):
    spin(sec, f.done)
    check(f.done(), 'timeout')
    return f.result()


def service(path, req):
    cls = {ChangeState.Request:ChangeState, SetBool.Request:SetBool, Trigger.Request:Trigger}[type(req)]
    client = n.create_client(cls, path)
    try:
        check(client.wait_for_service(timeout_sec=3.), path)
        # Hybrid A* precomputes the Dubins lookup before activation.
        timeout = 30. if path=='/planner_server/change_state' else 10.
        check(wait(client.call_async(req),timeout).success, path)
    finally:
        n.destroy_client(client)


def active(name):
    for transition in [1,3]:
        req = ChangeState.Request()
        req.transition.id = transition
        service('/'+name+'/change_state', req)


action_clients = {}


def action(cls, name, goal):
    key = cls,name
    if key not in action_clients:
        action_clients[key] = ActionClient(n, cls, name)
    client = action_clients[key]
    check(client.wait_for_server(timeout_sec=3.), name)
    handle = wait(client.send_goal_async(goal))
    check(handle.accepted, name)
    return handle


def pose():
    return tf.lookup_transform('map','base_footprint',rclpy.time.Time()).transform


def ready():
    for key, limit in [('odom',.15),('imu',.15),('odom_combined',.20),('scan',.35),
                       ('v',1.5),('local_costmap/costmap',.75)]:
        row = samples[key][-1]
        check(-.05 < now()-row[0]+row[1] < limit, 'stale '+key)
    check(10.8 < samples['v'][-1][2] < 12.7, 'voltage')
    check(n.count_publishers('/cmd_vel') == 0 and n.count_publishers('/nav_candidate') == 1,
          'velocity sources')


def main():
    if mode=='explore':
        from explore import request_driver
        request_driver('readonly')
    spin(10.,lambda: 'map' in last and len(samples['imu']) >= 90)
    print('streams', {k:len(v) for k,v in samples.items()},flush=True)
    check('map' in last, 'missing map')
    bias = float(np.mean([r[2] for r in samples['imu'][-60:]]))
    check(abs(bias)<.01 and max(abs(r[2]) for r in samples['imu'][-60:])<.04,'initial gyro')
    report['bias'] = bias
    if os.getenv('R550_VIEW_ONLY')=='1':
        from mapping import save_grid
        root = Path(folder)
        report['view_only'] = True
        start = now()
        while now()-start<1800 and not (root/'STOP').exists():
            spin(1.)
            check(not samples['cmd'] and n.count_publishers(topic)==0,'unexpected command source')
            if now()-start>30 and 'room_readonly_view' not in n.get_node_names():
                break
        report['final_map'] = save_grid(last['map'],root,'final')
        return
    active('planner_server')
    active('controller_server')
    spin(3.)
    if top:
        consumers = {e.node_name for e in n.get_subscriptions_info_by_topic('/scan')}
        report['top_scan']['consumers'] = sorted(consumers)
        check({'local_costmap','global_costmap'}.issubset(consumers) and
              n.count_publishers('/scan')==1,'top scan routing')
        check(min(r[2] for r in samples['scan'][-9:])>0,'invalid raw scan')
    if inspected:
        consumers = sorted({e.node_name for e in n.get_subscriptions_info_by_topic('/scan_filtered')})
        report['filter']['consumers'] = consumers
        check({'local_costmap','global_costmap'}.issubset(consumers), 'filtered costmap links')
        check(n.count_publishers('/scan_filtered')==1 and n.count_publishers('/scan')==1,
              'ambiguous scan source')
    start = now()
    spin(60. if mode == 'static' else 1.)
    stats = {}
    for key in ['odom','imu','odom_combined','scan']:
        rows = [r for r in samples[key] if r[0]>=start]
        stats[key] = [len(rows),max(b[0]-a[0] for a,b in zip(rows,rows[1:]))]
    fused = samples['odom_combined']
    drift = math.degrees(fused[-1][4]-next(r[4] for r in fused if r[0]>=start))
    report.update(stats=stats, drift=drift)
    print('static',stats,'drift',drift,'space',samples['scan'][-1][2],'V',samples['v'][-1][2],flush=True)
    ready()
    check(abs(drift)<1 and max(abs(r[2]) for r in samples['imu'][-60:]) < .04,'imu')
    check(abs(np.mean([r[2] for r in samples['imu'][-60:]])) < .01,'bias')
    check(all(abs(r[5])<=.005 and abs(r[6])<=.02 for r in samples['odom'][-40:]),'moving')
    for frame in ('laser','gyro_link','odom_combined'):
        tf.lookup_transform('map',frame,rclpy.time.Time())
    if mode=='lite-preview':
        from lite_preview import preview
        return preview(sys.modules[__name__])
    if mode in ('explore','explore-preview'):
        from explore import run
        if mode=='explore' and os.getenv('R550_LITE_ROOM')=='1':
            from lite_room import Room
            p = sys.modules[__name__]
            with Room(p) as room:
                if os.getenv('R550_TRACK'):
                    from tracking import track_room
                    return track_room(p,room,os.environ['R550_TRACK'])
                if os.getenv('R550_LINK_CHECK')=='1':
                    from explore import check_continuity
                    return check_continuity(p)
                return run(p,room)
        return run(sys.modules[__name__])
    if mode in ('mapping','preview','forward'):
        return map_run()
    navigate()


def map_run():
    maps = report['maps'] = []
    legs = report['legs'] = []
    root = Path(folder)
    pub = n.create_publisher(Twist, topic, 1) if mode in ('mapping','forward') else None
    spin(.6)
    maps.append(save_grid(last['map'],root,'initial'))
    for i in range(2 if mode=='mapping' else 1):
        ready()
        check(all(abs(r[5])<=.005 and abs(r[6])<=.02 for r in samples['odom'][-40:]), 'moving')
        check(max(abs(r[2]) for r in samples['imu'][-40:])<.04, 'gyro')
        check(not samples['cmd'] or samples['cmd'][-1][2:]==[0.,0.], 'pending command')
        for key in ('map','global_costmap/costmap'):
            check(now()-samples[key][-1][0]<2.0, 'stale '+key)
        check(n.count_publishers('/map')==1, 'map source')
        leg = root/('leg'+str(i+1))
        leg.mkdir()
        idx = {key:len(rows) for key,rows in samples.items()}
        try:
            navigate(pub, leg)
        finally:
            maps.append(save_grid(last['map'],root,'map'+str(i+1)))
        if mode=='preview':
            return
        check(samples['map'][-1][0]>report['stop']+1., 'no map update')
        end = pose()
        dx = end.translation.x-report['start_xy'][0]
        dy = end.translation.y-report['start_xy'][1]
        distance = math.hypot(dx,dy)
        legs.append(dict(path=report['path'], target=report['target'], distance=distance,
                         status=report['status'], sent=report['sent'], stop=report['stop'],
                         indices=idx, end={k:len(v) for k,v in samples.items()}))
        print('map',maps[-1],'TF distance',distance,flush=True)
        check(abs(distance-report['target'])<.065, 'localization mismatch')
        check(samples['cmd'][-1][2:]==[0.,0.], 'controller still active')
        for k in ('odom','imu','odom_combined','scan'):
            rows = samples[k][idx[k]:]
            check(len(rows)>20 and max(b[0]-a[0] for a,b in zip(rows,rows[1:])) <
                  (.35 if k=='scan' else .15), 'feedback gap '+k)
        check(all(r[2]>10.8 for r in samples['v'][idx['v']:]), 'low voltage')


def navigate(pub=None, leg=None):
    t = pose()
    for key in ('map','global_costmap/costmap','local_costmap/costmap'):
        grid = last[key]
        info = grid.info
        a = np.asarray(grid.data).reshape(info.height,info.width)
        x,y = [int((v-o)/info.resolution) for v,o in zip(
            (t.translation.x,t.translation.y) if key != 'local_costmap/costmap' else samples['odom_combined'][-1][2:4],
            (info.origin.position.x,info.origin.position.y))]
        np.save(Path(folder,key.split('/')[0]+'.npy'),a)
        report[key] = [x,y,info.resolution]
        print(key,x,y,a[y,x:x+12],flush=True)
    yaw = 2*math.atan2(t.rotation.z,t.rotation.w)
    c,s = math.cos(yaw),math.sin(yaw)
    distance = .25
    if mode in ('explore','explore-preview'):
        from frontiers import STEP
        distance = STEP
    if leg:
        distance = choose(last['map'],last['global_costmap/costmap'],t.translation.x,
                          t.translation.y,yaw,min(r[2] for r in samples['scan'][-10:]))
    report['target'] = distance
    report['start_xy'] = [t.translation.x,t.translation.y]
    plan = ComputePathToPose.Goal()
    plan.planner_id = 'GridBased'
    plan.goal.header.frame_id = 'map'
    plan.goal.pose.position.x = t.translation.x+distance*c
    plan.goal.pose.position.y = t.translation.y+distance*s
    plan.goal.pose.orientation = t.rotation
    result = wait(action(ComputePathToPose,'compute_path_to_pose',plan).get_result_async())
    path = result.result.path
    coords = []
    for p in path.poses:
        x,y = p.pose.position.x-t.translation.x,p.pose.position.y-t.translation.y
        coords.append([c*x+s*y,c*y-s*x])
    report['path'] = coords
    print('plan',result.status,len(coords),coords[::3],flush=True)
    check(result.status==4 and len(coords)>2 and abs(coords[-1][0]-distance)<.025 and
          all(-.045<x<distance+.03 and abs(y)<.045 for x,y in coords), 'not a straight plan')
    if mode in ('explore','explore-preview'):
        # Observe feedback timing after planner activity before arming.
        # Only while disabled. Discard queued planner callbacks, then require
        # two contiguous healthy seconds. Never relax active motion checks.
        start = now()
        spin(2.)
        while True:
            end = now()
            peaks,healthy = feedback_window(samples,end-2.,end)
            report['post_plan_age'] = peaks
            if healthy:
                break
            check(end-start<6. and not Path(folder,'STOP').exists(),'post-plan feedback timeout')
            spin(.10)
        report.setdefault('post_plan_windows',[]).append(dict(wait=end-start,peak=peaks))
        ready()
        return coords
    goal = FollowPath.Goal()
    goal.controller_id = 'FollowPath'
    goal.goal_checker_id = 'goal_checker'
    goal.path = path
    if mode in ('forward','mapping'):
        return forward(goal, pub, leg)
    handle = action(FollowPath,'follow_path',goal)
    done = handle.get_result_async()
    spin(.8)
    cancel = wait(handle.cancel_goal_async())
    status = wait(done).status
    spin(.6)
    commands = samples['cmd']
    print('cancel',status,len(commands),commands[:2],commands[-1:],flush=True)
    report['status'] = status
    check(cancel.goals_canceling and status==5 and commands and
          any(r[2]>0 for r in commands) and commands[-1][2:]==[0.,0.],'cancel')


def forward(goal, pub, leg):
    out = leg or Path(folder)
    base = samples['odom'][-1][2]
    offset = len(samples['cmd'])
    check(report['mode'] in ('forward','mapping') and min(r[2] for r in samples['scan'][-10:])>=.95,
          'front clearance')
    check(all(count>0 and gap<(.35 if k=='scan' else .15)
              for k,(count,gap) in report['stats'].items()), 'preflight gap')
    if pub is None:
        pub = n.create_publisher(Twist, topic, 1)
    spin(.5)
    enable = '/ascend_r550_driver/enable'
    def guards():
        ready()
        check(pub.get_subscription_count()==1 and n.count_publishers(topic)==1, 'command source')
        check(samples['scan'][-1][2]>.50, 'obstacle')
        check(abs(samples['imu'][-1][2])<.4, 'angular rate')
        x,y,heading,v,w = samples['odom'][-1][2:]
        check(-.015<x-base<report['target']-.03 and abs(y)<.035 and -.025<v<.20 and abs(w)<.8,'odometry')
        check(abs(heading)<.10 and abs(samples['odom_combined'][-1][4])<.10,'heading')
    guards()
    check((leg or offset==0) and len(samples['cmd'])==offset, 'unexpected commands')
    np.savez(out/'before.npz',ranges=np.array(raw_scans),
             angles=last['scan'].angle_min+np.arange(len(last['scan'].ranges))*last['scan'].angle_increment)
    handle = None
    done = None
    try:
        service(enable,SetBool.Request(data=True))
        for _ in range(3):
            pub.publish(Twist())
            spin(.04)
        guards()
        handle = action(FollowPath,'follow_path',goal)
        done = handle.get_result_async()
        start = now()
        sent = report['sent'] = []
        seen = 0
        while not done.done():
            spin(.006)
            guards()
            elapsed = now()-start
            check(elapsed<4.5 and (elapsed<2.0 or samples['odom'][-1][2]-base>.01),'time')
            cmds = samples['cmd'][offset:]
            if not cmds:
                check(elapsed<.18,'no command')
                continue
            check(now()-cmds[-1][0]<.15,'controller timeout')
            if len(cmds)==seen:
                continue
            vx = next_command(cmds[seen:])
            seen = len(cmds)
            if vx is None:
                break
            msg = Twist()
            msg.linear.x = vx
            pub.publish(msg)
            sent.append([now(),vx])
    finally:
        report['stop'] = now()
        pub.publish(Twist())
        try:
            service(enable,SetBool.Request(data=False))
            if done is not None:
                spin(.4,done.done)
                if not done.done():
                    wait(handle.cancel_goal_async())
                report['status'] = wait(done).status
        finally:
            for _ in range(8):
                pub.publish(Twist())
                spin(.05)
            spin(12.5)
            np.save(out/'after.npy', np.array(raw_scans))
            report['stationary'] = all(abs(r[5])<=.005 and abs(r[6])<=.02
                                       for r in samples['odom'][-40:])
            print('stop',report.get('status'),report['stationary'],samples['odom'][-1],
                  samples['odom_combined'][-1],samples['scan'][-1],flush=True)
    ready()
    check(all(abs(r[2])<.035 for r in samples['imu'][-40:]), 'gyro after stop')
    check(report['status']==4 and report['stationary'] and sent,'review motion')


try:
    main()
    report['ok'] = True
except Exception as error:
    report.update(ok=False, failure=str(error))
    raise
finally:
    for client in action_clients.values():
        client.destroy()
    if preview_scans:
        np.save(Path(folder,'preview.npy'),np.asarray(preview_scans))
    Path(folder,'report.json').write_text(json.dumps(report))
    n.destroy_node()
    rclpy.shutdown()
