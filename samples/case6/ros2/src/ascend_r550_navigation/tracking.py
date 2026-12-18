"""Follow Nav2 paths with the supervised top-mounted X10 and room driver."""
import json
import gc
import copy
import math
import sys
import numpy as np
from pathlib import Path

from chassis.r550_ground import check
from explore import late_motion, position, static_check
from frontiers import TURN_CLEARANCE_M, wrap
from mapping import save_grid


def validate_path(points, pose, origin, radius):
    check(len(points)>=2 and math.dist(points[0],pose[:2])<.04,'path start moved')
    check(all(math.dist(q,origin)+TURN_CLEARANCE_M<=radius for q in points),'room boundary')
    check(all(math.dist(a,b)<.10 for a,b in zip(points,points[1:])),'path discontinuity')


def bounded(v,w):
    check(math.isfinite(v) and math.isfinite(w),'invalid Nav2 velocity')
    scale = max(1.,abs(v)/.10,abs(w)/.40)
    return v/scale,w/scale


def latest(batch,now):
    # Process zero and direction transitions even if DDS delivered a burst.
    commands = [bounded(*row[2:]) for row in batch]
    if (0.,0.) in commands:
        return 0.,0.
    v,w = commands[-1]
    if any(bool(x)!=bool(v) or x*v<0 for x,_ in commands):
        return 0.,0.
    check(-.05<now-batch[-1][0]+batch[-1][1]<.15,'stale controller command')
    return v,w


def arc_command(v,w):
    check(math.isfinite(v) and math.isfinite(w) and v!=0,'pivot rejected')
    # The global planner requests R >= 0.40 m. Leave room for tracking
    # corrections but never allow a stationary inside wheel.
    check(abs(w)*.32<=abs(v)+1e-9,'arc too tight')
    # Preserve curvature. The last .20 rad/s arc coasted 10.2 degrees.
    # Lower command for supervised validation; actual coast is checked below.
    scale = max(1.,abs(v)/(.05 if v<0 else .08),abs(w)/.09)
    return v/scale,w/scale


def arc_clear(scan,v,w,rows=None):
    # Upper bound on the measured body: intersect axle disk with width
    # strip. Keep rear swing. Allow 11 degrees of yaw error at either end.
    ranges = np.asarray(scan.ranges)
    if rows is not None:
        check(len(rows)==3 and all(len(r)==len(ranges) for r in rows),'scan geometry changed')
        check(abs(scan.angle_increment*(len(ranges)-1))>=6.25,'partial scan')
        ranges = np.asarray(rows)
    valid = np.isfinite(ranges)&(ranges>=scan.range_min)&(ranges<=scan.range_max)&(ranges>0)
    if v<0:
        # Require actual returns on both sides of the rear axis.
        theta = scan.angle_min+np.arange(ranges.shape[-1])*scan.angle_increment
        rear = np.arctan2(-np.sin(theta),-np.cos(theta))
        for lo in range(-30,30,10):
            sector = (rear>=math.radians(lo))&(rear<math.radians(lo+10))
            check(np.all(valid[...,sector].any(axis=-1)),'rear scan coverage')
    check(np.all(valid.sum(axis=-1)>=200),'insufficient arc scan')
    idx = np.nonzero(valid & (ranges<=.121+.36+.24+.01))
    angles = scan.angle_min+scan.angle_increment*idx[-1]
    x = (.121+ranges[idx]*np.cos(angles))[:,None]
    y = (ranges[idx]*np.sin(angles))[:,None]
    t = np.linspace(0.,3.,25)
    dx = v*t*np.sinc(w*t/np.pi)
    dy = v*t*np.sinc(w*t/(2*np.pi))*np.sin(w*t/2)
    lateral = .12+.06+.01+.287*math.sin(math.radians(11))
    radius = TURN_CLEARANCE_M+.01
    # Also cover straight rolling during controller delay and braking.
    stop = .05+(.35+.20)*.20
    along = x if v>0 else -x
    if np.any(((along-np.clip(along,0.,stop))**2+y*y<=radius**2)&(abs(y)<=lateral)):
        return False
    across = -(x-dx)*np.sin(w*t)+(y-dy)*np.cos(w*t)
    return not np.any(((x-dx)**2+(y-dy)**2<=radius**2)&(abs(across)<=lateral))


def route_clear(p,v,w):
    check(len(p.samples['scan'])>=3 and all(r[2]>0 and r[3]>0
          for r in p.samples['scan'][-3:]),'incomplete scan history')
    return arc_clear(p.last['scan'],v,w,p.raw_scans[-3:])


def forward_pairs(rows,direction=1):
    # Both wheel estimates must follow the selected direction.
    run = best = 0
    for row in rows:
        run = run+1 if direction*row[5]-.177*abs(row[6])/2>.005 else 0
        best = max(run,best)
    return best


def bearing(points, pose):
    x,y,yaw = pose
    point = next((q for q in points if math.dist(q,(x,y))>=.36),points[-1])
    return wrap(math.atan2(point[1]-y,point[0]-x)-yaw)


def tf_pause(age,entry,actions):
    check(math.isfinite(age) and age>-.30,'invalid tracking TF')
    if age<.35:
        return False
    check(not entry['pilot'] and not actions[-2].get('tf_pause'),'stale tracking TF')
    entry.update(tf_pause=age,stop_reason='wait for fresh TF and replan')
    return True


def local_frame(p):
    tf = p.tf.lookup_transform('odom_combined','map',p.rclpy.time.Time())
    age = p.time.time()-p.rclpy.time.Time.from_msg(tf.header.stamp).nanoseconds*1e-9
    check(-.30<age<.35,'old map correction')
    t,q = tf.transform.translation,tf.transform.rotation
    return t.x,t.y,2*math.atan2(q.z,q.w)


def to_local(path,frame):
    # Send an actual rigid transform of every point, retaining the map path
    # for replanning. RPP and the local costmap now use the same frame.
    check(path.header.frame_id=='map','unexpected plan frame')
    x,y,a = frame
    c,s = math.cos(a),math.sin(a)
    result = copy.deepcopy(path)
    result.header.frame_id = 'odom_combined'
    for point in result.poses:
        check(point.header.frame_id in ('','map'),'mixed plan frames')
        point.header.frame_id = 'odom_combined'
        t,q = point.pose.position,point.pose.orientation
        t.x,t.y = x+c*t.x-s*t.y,y+s*t.x+c*t.y
        yaw = a+2*math.atan2(q.z,q.w)
        q.z,q.w = math.sin(yaw/2),math.cos(yaw/2)
    return result


def verify_pilot(entry,delta,distance):
    check(entry.get('stop_reason')=='initial stop check' and entry['status']==5,
          'initial movement or cancellation not verified')
    check(abs(entry['coast_deg'])<=5 and entry['peak_coast_deg']<=5,
          'initial brake excess yaw')
    check(.005<distance<.15 and entry['forward_progress']*entry.get('direction',1)>0,'initial travel mismatch')
    check(entry['paired_forward']>=3,'two-wheel drive not verified')
    check(entry['brake_travel']<=.05,'excess braking distance')


def isolated(p,live):
    check(p.n.count_publishers(p.topic)==int(live) and
          [e.node_name for e in p.n.get_subscriptions_info_by_topic('/nav_candidate')]
          ==[p.n.get_name()] and
          [e.node_name for e in p.n.get_publishers_info_by_topic('/nav_candidate')]
          ==['controller_server'],'unexpected controller connection')


def progress_abort(entry,log,offset):
    # Humble FollowPath.Result is Empty. Only accept the progress checker's
    # specific abort for this goal, never an arbitrary controller failure.
    if entry['status']!=6 or entry['pilot'] or entry.get('late_motion') is not None:
        return False
    with log.open('rb') as stream:
        stream.seek(offset)
        messages = stream.read().splitlines()
    return any(b'[controller_server]' in line and b'Failed to make progress' in line
               for line in messages)


def follow(p,room,path,pub,entry,origin,radius):
    live = pub is not None
    goal = p.FollowPath.Goal()
    goal.controller_id,goal.goal_checker_id = 'FollowPath','goal_checker'
    req = '/ascend_r550_driver/enable'
    rows = p.samples['cmd']
    points = [[q.pose.position.x,q.pose.position.y] for q in path.poses]
    p.spin(.25)
    bias = static_check(p,tracking=True)
    start_pose = position(p,tracking=True)
    validate_path(points,start_pose,origin,radius)
    target = bearing(points,start_pose)
    entry.update(before=start_pose,bearing=target)
    isolated(p,live)
    room.guard()
    check(not room.pending,'goal superseded')
    frame = local_frame(p)
    entry['map_to_local'] = frame
    goal.path = to_local(path,frame)
    controller_log = Path(p.folder)/'controller_server.log'
    log_start = controller_log.stat().st_size
    handle = p.action(p.FollowPath,'follow_path',goal)
    result = handle.get_result_async()
    armed = False
    start = p.now()
    first = len(rows)
    sent = 0
    try:
        # DDS setup and the first planner response can queue old callbacks.
        # Drain them while disabled, before acquiring a motor lease.
        p.spin(.5,lambda:len(rows)>first or result.done())
        p.spin(.10)
        current = position(p,tracking=True)
        bias = static_check(p,tracking=True)
        check(not result.done() and len(rows)>first and p.now()-rows[-1][0]<.20,
              'no fresh controller output')
        check(math.dist(start_pose[:2],current[:2])<.04 and
              abs(wrap(start_pose[2]-current[2]))<.05,'pose shift before tracking')
        room.guard()
        check(not room.pending,'frontier changed')
        v,w = rows[-1][2:]
        if live and math.isfinite(v) and math.isfinite(w) and abs(w)*.32>abs(v)+1e-9:
            entry['reject'] = 'arc too tight'
        else:
            initial_v,initial_w = arc_command(v,w)
            if not route_clear(p,initial_v,initial_w):
                check(live,'initial arc obstructed')
                entry['reject'] = 'initial arc obstructed'
        if entry.get('reject'):
            return False
        entry['initial_velocity'] = [initial_v,initial_w]
        direction = 1 if initial_v>0 else -1
        entry['direction'] = direction
        entry['pilot'] = live and not any(a.get('stop_verified') and a.get('direction')==direction
                                          for a in p.report['actions'])
        start = p.now()
        first = len(rows)
        if live:
            selector = 'track' if direction==1 else 'reverse_track'
            p.service('/ascend_r550_driver/select_'+selector,p.Trigger.Request())
            armed = True
            p.service(req,p.SetBool.Request(data=True))
            for _ in range(3):
                pub.publish(p.Twist())
                p.spin(.04)
        index = len(rows)
        last_loop = p.now()
        moving_since = None
        imu = p.samples['imu']
        cursor = len(imu)
        last = imu[-1][0]
        yaw = 0.
        while not result.done():
            p.spin(.01)
            room.guard()
            p.ready()
            isolated(p,live)
            check(not room.pending,'goal superseded')
            now = p.now()
            check(now-last_loop<.15,'tracking executor delay')
            last_loop = now
            if now-start>=(7. if live or entry.get('test_progress') else 5.5):
                entry['stop_reason'] = 'replan' if live else 'shadow cancel'
                break
            check(now-(rows[-1][0] if len(rows)>first else start)<.20,'controller timeout')
            check(now-p.samples['map'][-1][0]<2. and
                  now-p.samples['global_costmap/costmap'][-1][0]<.8,'map timeout')
            transform = p.tf.lookup_transform('map','base_footprint',p.rclpy.time.Time())
            age = p.time.time()-p.rclpy.time.Time.from_msg(transform.header.stamp).nanoseconds*1e-9
            if not sent and age>=.15:
                # Still neutral after the enable handshake. Wait for a new
                # correction and discard candidates computed before it.
                check(now-start<2.,'no fresh TF before motion')
                if live:
                    pub.publish(p.Twist())
                index = len(rows)
                entry['neutral_wait'] = now-start
                continue
            entry['max_tf_age'] = max(age,entry.get('max_tf_age',0.))
            if age>=.35:
                for parent,child in (('map','odom_combined'),('odom_combined','base_footprint')):
                    link = p.tf.lookup_transform(parent,child,p.rclpy.time.Time())
                    entry['age_'+parent] = p.time.time()-p.rclpy.time.Time.from_msg(link.header.stamp).nanoseconds*1e-9
            if live and sent and tf_pause(age,entry,p.report['actions']):
                break
            check(-.30<age<.35,'stale tracking TF')
            xy = transform.transform.translation
            current_frame = local_frame(p)
            def local_xy(f):
                c,s = math.cos(f[2]),math.sin(f[2])
                return f[0]+c*xy.x-s*xy.y,f[1]+s*xy.x+c*xy.y
            check(math.dist(local_xy(frame),local_xy(current_frame))<.04 and
                  abs(wrap(frame[2]-current_frame[2]))<.05,'map correction during tracking')
            check(math.dist((xy.x,xy.y),origin)+TURN_CLEARANCE_M<=radius,'outside room')
            for t,_,w in imu[cursor:]:
                check(0<t-last<=.15,'tracking IMU gap')
                yaw += (w-bias)*(t-last)
                last = t
                cursor += 1
            rate = imu[-1][2]-bias
            if live and sent and entry['pilot']:
                vx = p.samples['odom'][-1][5]
                moving = abs(vx)>.01 or abs(rate)>.05
                if moving_since is None:
                    elapsed = now-entry['first_command']
                    check(elapsed<3.2,'pilot motor response timeout')
                    if moving:
                        entry['startup_s'] = elapsed
                if moving:
                    moving_since = moving_since or now
                if moving_since is not None and now-moving_since>=.18:
                    entry['brake_trigger'] = 'drive stop check'
                    entry['stop_reason'] = 'initial stop check'
                    break
            if live and sent and index==len(rows) and p.samples['scan'][-1][0]!=checked_scan:
                checked_scan = p.samples['scan'][-1][0]
                if not route_clear(p,*entry['last_command']):
                    entry['reject'] = 'arc obstructed'
                    break
            if result.done() or index==len(rows):
                continue
            v,w = latest(rows[index:],now)
            index = len(rows)
            if v==w==0:
                entry['stop_reason'] = 'controller zero'
                break
            if v*direction<0:
                entry['stop_reason'] = 'direction change'
                break
            if live and sent and abs(w)*.32>abs(v)+1e-9:
                entry['reject'] = 'arc too tight'
                break
            v,w = arc_command(v,w)
            mode = 'drive'
            if not route_clear(p,v,w):
                check(live and sent,'arc obstructed')
                entry['reject'] = 'arc obstructed'
                break
            checked_scan = p.samples['scan'][-1][0]
            check(abs(rate)<.65 and -.01<=direction*p.samples['odom'][-1][5]<=.20,'drive feedback')
            entry['curved_commands'] = entry.get('curved_commands',0)+int(abs(w)>.01)
            entry.setdefault('first_command',now)
            if live:
                cmd = p.Twist()
                cmd.linear.x,cmd.angular.z = float(v),float(w)
                pub.publish(cmd)
            sent += 1
            entry.update(mode=mode,commands=sent,last_command=[v,w])
    finally:
        stop = p.now()
        entry['stop'] = stop
        try:
            if armed:
                try:
                    pub.publish(p.Twist())
                finally:
                    p.service(req,p.SetBool.Request(data=False))
        finally:
            try:
                if not result.done():
                    p.wait(handle.cancel_goal_async())
                entry['status'] = p.wait(result).status
            finally:
                p.spin(12.5 if armed else .6)
                entry['late_motion'] = late_motion(p.samples,stop,bias,forward_arc=True)
                if not armed and entry.get('reject'):
                    check(entry.get('status') in (4,5) and not any(rows[-1][2:]),
                          'rejected path cancellation failed')
                if armed and sent:
                    od = p.samples['odom']
                    entry['paired_forward'] = forward_pairs(
                        [r for r in od if entry['first_command']<=r[0]<=stop],direction)
                    entry['brake_travel'] = sum(abs(b[5])*(b[0]-a[0])
                        for a,b in zip(od,od[1:]) if b[0]>=stop)
    no_progress = progress_abort(entry,controller_log,log_start)
    check((entry['status'] in (4,5) or no_progress) and entry['late_motion'] is None,
          'controller or stop failure')
    check(sent>0 and rows[-1][0]>=stop-.15 and not any(rows[-1][2:]),'missing controller zero')
    check(all(not any(r[2:]) for r in rows[first:] if r[0]>stop+.20),'command after cancel')
    static_check(p,tracking=True)
    entry['after'] = position(p,tracking=True)
    if not live:
        if entry.get('test_progress'):
            check(no_progress,'Nav2 did not report stalled shadow path')
            entry['recovery'] = 'Nav2 progress abort'
        else:
            check(entry['status']==5,'shadow cancellation failed')
        return
    for key,limit in [('imu',.15),('odom',.15),('scan',.35)]:
        samples = [r for r in p.samples[key] if r[0]>=start]
        check(samples and samples[0][0]-start<limit and
              all(0<b[0]-a[0]<=limit for a,b in zip(samples,samples[1:])),key+' gap')
    check(p.samples['map'][-1][0]>stop+1.,'map not refreshed')
    tail = peak = 0.
    for t,_,w in imu[cursor:]:
        tail += (w-bias)*(t-last)
        peak = max(peak,abs(tail))
        last = t
    entry['coast_deg'] = math.degrees(tail)
    entry['peak_coast_deg'] = math.degrees(peak)
    delta = wrap(entry['after'][2]-start_pose[2])
    entry['forward_progress'] = sum((end-begin)*f for end,begin,f in zip(
        entry['after'][:2],start_pose[:2],(math.cos(start_pose[2]),math.sin(start_pose[2]))))
    check(entry['brake_travel']<=.05 and entry['peak_coast_deg']<=5,'drive braking excess')
    check(abs(wrap(delta-yaw-tail))<math.radians(5),'tracking yaw mismatch')
    if entry['pilot']:
        verify_pilot(entry,delta,math.dist(entry['after'][:2],start_pose[:2]))
        entry['stop_verified'] = True
        return False
    if no_progress:
        entry['recovery'] = 'Nav2 progress abort'
        return False
    if entry.get('tf_pause'):
        recovered = local_frame(p)
        def project(f):
            x,y = entry['after'][:2]
            c,s = math.cos(f[2]),math.sin(f[2])
            return f[0]+c*x-s*y,f[1]+s*x+c*y
        check(math.dist(project(frame),project(recovered))<.04 and
              abs(wrap(frame[2]-recovered[2]))<.05,'map correction after TF pause')
        entry['tf_recovered'] = True
        return False
    return entry['status']==4


def track_room(p,room,mode):
    check(p.top and mode in ('shadow','live'),'invalid tracking profile')
    live = mode=='live'
    pub = p.n.create_publisher(p.Twist,p.topic,1) if live else None
    key = (p.FollowPath,'follow_path')
    if key not in p.action_clients:
        p.action_clients[key] = p.ActionClient(p.n,*key)
    check(p.action_clients[key].wait_for_server(timeout_sec=5.),'follow_path unavailable')
    root = Path(p.folder)
    p.spin(2.)
    origin = position(p,tracking=True)[:2]
    radius = float(sys.argv[6])
    actions,maps = [],[]
    p.report.update(tracking=mode,actions=actions,maps=maps,coverage_confirmed=False)
    def snapshot():
        maps.append(save_grid(p.last['map'],root,'room%03d'%len(maps)))
        (root/'progress.json').write_text(json.dumps(dict(actions=actions,maps=maps)))
    snapshot()
    for _ in range(int(sys.argv[5])):
        p.spin(.5)
        static_check(p,tracking=True)
        pose = position(p,tracking=True)
        path = room.plan(pose,origin,radius,tracking=True)
        if path is None:
            return
        entry = dict(plan=len(room.attempts)-1,
                     pilot=live and not any(a.get('stop_verified') for a in actions))
        if not live and not actions and int(sys.argv[5])>1:
            entry['test_progress'] = True
        actions.append(entry)
        # Match the ground executor: collect cycles while disarmed, outside
        # the command callback loop. Reference counting remains active.
        collect = gc.isenabled()
        if collect:
            gc.collect()
            gc.disable()
        try:
            arrived = follow(p,room,path,pub,entry,origin,radius)
        finally:
            if collect:
                gc.enable()
            snapshot()
            print('tracking',entry,flush=True)
        if entry.get('recovery'):
            # Ask ComputePathToPose for a fresh path after verified stopping.
            # Return a repeatedly blocked goal to explore_lite for replacement.
            if len(actions)>1 and actions[-2].get('recovery') and (
                    room.attempts[actions[-2]['plan']]['target']==room.attempts[entry['plan']]['target']):
                room.retire(False)
            continue
        if not live:
            p.report['termination'] = 'isolated controller check'
            return
        if entry.get('reject'):
            room.retire(False)
        elif arrived:
            room.retire(True)
    p.report['termination'] = 'action budget'
