"""Single-axis exploration on the existing supervised R550 driver."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import gc
import json
import math
import os
from pathlib import Path
import select as io
import sys

import numpy as np

from chassis.r550_ground import check, clearance
from echo_model import load_profile, rotation_gap
from chassis.r550_heading import Heading
from frontiers import STEP, TURN_CLEARANCE_M, TURN_DRIFT_M, forward_clear, permit, select, verify_step, wrap
from mapping import save_grid
from top_scan import feedback_window


def grid_digest(grid):
    return hashlib.sha256(grid.data.tobytes()).hexdigest()


def relative_xy(x,y,start):
    x0,y0,yaw0 = start
    c,s = math.cos(yaw0),math.sin(yaw0)
    return ((x-x0)*c+(y-y0)*s, (y-y0)*c-(x-x0)*s)


def feedback_continuous(samples,key,start,stop,limit):
    """Keep the strict motion limit; identify delayed EKF delivery at rest."""
    rows = samples[key]
    for a,b in zip(rows,rows[1:]):
        if a[0]<start or b[0]-a[0]<=limit:
            continue
        # Only the filtered pose has a 200 ms freshness budget in ready().
        # Require continuous original stamps, independent stillness and
        # fresh fused data on both sides. Raw feedback is never exempt.
        if (key!='odom_combined' or a[0]<stop+1.5 or
                not 0<b[0]-b[1]-(a[0]-a[1])<=limit or
                not -.05<=a[1]<.20 or not -.05<=b[1]<.20 or
                b[0]-a[0]+max(0.,a[1])>=.20):
            return False
        for source in ('imu','odom'):
            window = [r for r in samples[source] if a[0]-.5<=r[0]<=b[0]+.10]
            if (len(window)<8 or window[0][0]>a[0]-.35 or window[-1][0]<b[0]-.05
                    or any(not 0<y[0]-x[0]<=.15 for x,y in zip(window,window[1:]))):
                return False
            if any((abs(r[2])>=.04 if source=='imu' else
                    abs(r[5])>.005 or abs(r[6])>.02) for r in window):
                return False
    return True


def request_driver(axis):
    fd = int(sys.argv[4])
    key = {'readonly':b'0','left':b'L','right':b'R','forward':b'F'}[axis]
    check(os.write(fd,key)==1 and io.select([fd],[],[],8)[0] and os.read(fd,1)==key,
          'driver switch failed')


def position(p,tracking=False):
    # Only called with the motor disabled. Wait for a new SLAM transform
    # after driver replacement; do not use a cached pose beyond its TTL.
    start = p.now()
    while True:
        transform = p.tf.lookup_transform('map','base_footprint',p.rclpy.time.Time())
        stamp = transform.header.stamp
        age = p.time.time()-stamp.sec-stamp.nanosec*1e-9
        if -.3 < age < .35:
            break
        check(getattr(p,'top',False) and .35<=age and p.now()-start<2.,'stale TF')
        check(not (Path(p.folder)/'STOP').exists(),'operator stop')
        p.spin(.05)
    if p.now()-start>=.04:
        if tracking:
            static_check(p,tracking=True)
        else:
            static_check(p)
        p.report.setdefault('tf_waits',[]).append([p.now()-start,age])
    t = transform.transform
    return (t.translation.x,t.translation.y,2*math.atan2(t.rotation.z,t.rotation.w))


ECHO_BINS = load_profile()


def rotation_space(p):
    if getattr(p,'top',False):
        rows = p.samples['scan'][-3:]
        check(len(rows)==3,'insufficient full scans')
        return min(row[3] for row in rows)
    m = p.last['scan']
    angles = m.angle_min+np.arange(len(m.ranges))*m.angle_increment
    rows = p.raw_scans[-3:]
    if os.getenv('R550_INSPECTED_POSTS')=='1':
        return rotation_gap(p.raw_scans,angles,ECHO_BINS)
    return clearance(rows,angles,True)


def static_check(p, tracking=False):
    p.ready()
    for name in ('/odom','/imu/data_raw','/PowerVoltage','/scan','/map','/odom_combined'):
        check(p.n.count_publishers(name)==1, 'unexpected source '+name)
    for name,limit in [('map',2.),('global_costmap/costmap',.8)]:
        check(p.now()-p.samples[name][-1][0]<limit, 'stale '+name)
    if not tracking:
        check(not p.samples['cmd'],'unexpected Nav2 command')
    check(all(abs(r[5])<=.005 and abs(r[6])<=.02 for r in p.samples['odom'][-40:]),
          'not stationary')
    gyro = [r[2] for r in p.samples['imu'][-40:]]
    check(len(gyro)==40 and max(map(abs,gyro))<.04 and abs(np.mean(gyro))<.01,'gyro')
    return float(np.mean(gyro))


def late_motion(samples, stop, bias, *, forward_arc=False):
    # Re-arm the restart detector after a quiet interval even if the
    # chassis was moving at the instant the zero command was sent.
    for key in ('imu','odom'):
        quiet = None
        for row in samples[key]:
            t = row[0]-stop
            if not 0 <= t < 2.:
                continue
            moving = (abs(row[2]-bias)>.05 if key=='imu' else
                      abs(row[5])>.01 or abs(row[6])>.05)
            if forward_arc and key=='imu' and not moving:
                # An arc may have very little yaw while still rolling.
                # Do not arm the IMU restart detector during measured travel.
                if any(abs(o[0]-row[0])<=.03 and abs(o[5])>.01
                       for o in samples['odom'] if stop<=o[0]<stop+2.):
                    quiet = None
                    continue
            if not moving:
                if quiet is None:
                    quiet = t
            else:
                if quiet is not None and t-quiet>=.20:
                    return dict(source=key,seconds=t,reason='delayed turn onset'
                                if key=='imu' and quiet==0 else 'restart after rest')
                quiet = None
    # A delayed start can finish entirely inside the usual settling window.
    prior = [r for r in samples['imu'] if stop-.25<=r[0]<=stop]
    if len(prior)>=3 and all(abs(r[2]-bias)<.05 for r in prior):
        last = stop
        angle = 0.
        for stamp,_,rate in samples['imu']:
            if not stop<stamp<=stop+2.:
                continue
            check(stamp-last<=.15,'settling IMU gap')
            angle += (stamp-last)*(rate-bias)
            last = stamp
            if abs(math.degrees(angle))>5:
                return dict(source='imu',seconds=stamp-stop,reason='delayed turn onset',
                            degrees=math.degrees(angle))
    for key in ('imu','odom'):
        for row in samples[key]:
            if row[0] < stop+2.:
                continue
            if (abs(row[2]-bias)>.05 if key=='imu' else
                    abs(row[5])>.01 or abs(row[6])>.05):
                return dict(source=key,seconds=row[0]-stop)
    return None


def execute(p, pub, axis, entry, root, room=None):
    # Keep automatic cyclic collection out of this bounded command and
    # braking interval. Reference counting remains active throughout.
    defer = room is not None and gc.isenabled()
    if defer:
        gc.disable()
    try:
        return execute_segment(p,pub,axis,entry,root,room)
    finally:
        if defer:
            gc.enable()


def verify_room_turn(axis, before, after, measured):
    """Accept real angular progress only when SLAM and the IMU agree."""
    sign = {'left':1, 'right':-1}[axis]
    yaw = sign*math.degrees(wrap(after[2]-before[2]))
    check(5 < measured < 95 and 5 < yaw < 95 and abs(yaw-measured)<5
          and math.dist(before[:2],after[:2])<TURN_DRIFT_M,
          'inconsistent room turn')
    return yaw


def execute_segment(p,pub,axis,entry,root,room):
    turn = axis!='forward'
    sign = -1 if axis=='right' else 1
    heading = Heading(90,right=sign<0,adaptive=getattr(p,'top',False)) if turn else None
    bias = static_check(p)
    gap = rotation_space(p) if turn else 0.
    entry['pre_enable_gap'] = gap
    if turn and gap<=TURN_CLEARANCE_M:
        np.save(root/'blocked.npy',np.asarray(p.raw_scans))
        entry['held'] = 'rotation blocked after driver switch'
        raise ObstacleStop(entry['held'])
    permit(p.samples['v'][-1][2],min(r[2] for r in p.samples['scan'][-9:]),gap,axis)
    check(pub.get_subscription_count()==1 and p.n.count_publishers(p.topic)==1,'axis link')
    check(not (root/'STOP').exists(), 'operator stop')
    service = '/ascend_r550_driver/enable'
    def send(value):
        cmd = p.Twist()
        if turn:
            cmd.angular.z = float(sign*value)
        else:
            cmd.linear.x = float(value)
        pub.publish(cmd)

    yaw = 0.
    odom_start = p.samples['odom'][-1][2:5]
    x0,y0,_ = odom_start
    entry['odom_start'] = odom_start
    blocked = None
    try:
        if room:
            room.guard()
            check(not room.pending,'frontier changed before enable')
        p.service(service,p.SetBool.Request(data=True))
        for _ in range(3):
            send(0.)
            p.spin(.04)
        if room:
            room.guard()
            check(not room.pending,'frontier changed during neutral handshake')
        start = p.now()
        index = len(p.samples['imu'])
        last = p.samples['imu'][-1][0]
        next_send = start
        next_scan = 0
        speed = .4 if turn else .1
        while True:
            p.spin(.006)
            p.ready()
            now = p.now()
            check(not (root/'STOP').exists() and not p.samples['cmd'], 'stop or competing command')
            if room:
                room.guard()
            check(pub.get_subscription_count()==1 and p.n.count_publishers(p.topic)==1,'source')
            if len(p.raw_scans)<3 or p.samples['scan'][-1][0]!=next_scan:
                next_scan = p.samples['scan'][-1][0]
                gap = rotation_space(p) if turn else p.samples['scan'][-1][2]
                if not gap > (TURN_CLEARANCE_M if turn else .50):
                    blocked = list(p.raw_scans)
                    entry['blocked'] = dict(at=next_scan, distance=float(gap),
                                            angle_min=p.last['scan'].angle_min,
                                            increment=p.last['scan'].angle_increment)
                    break
            x,y,_,v,w = p.samples['odom'][-1][2:]
            delta,across = relative_xy(x,y,odom_start)
            elapsed = now-start
            while index<len(p.samples['imu']):
                stamp,_,rate = p.samples['imu'][index]
                check(0<stamp-last<=.15,'IMU gap')
                yaw += (stamp-last)*(rate-bias)
                last = stamp
                index += 1
                if turn:
                    speed = heading.update(stamp,sign*math.degrees(yaw),sign*(rate-bias))
                else:
                    check(abs(rate)<.4 and abs(yaw)<.10,'straight heading')
            if turn:
                check(abs(v)<.09 and abs(w)<1.8 and math.hypot(delta,across)<TURN_DRIFT_M and
                      sign*yaw>-.08,'turn feedback')
                check(elapsed<15 and (elapsed<5 or sign*yaw>.015),'turn timeout')
                if heading.stopped:
                    reason = heading.history[-1][-2]
                    if room is not None and reason=='stall':
                        # Stop now. Decide on recovery only after all tail checks.
                        entry['turn_stalled'] = True
                    else:
                        check(reason=='stop','turn stall')
                    break
            else:
                check(-.025<v<.20 and abs(w)<.8 and -.015<delta<STEP-.03 and
                      abs(across)<.035,'straight feedback')
                check(elapsed<4.5 and (elapsed<2 or delta>.01),'straight timeout')
                if delta>=STEP-.07:
                    break
            if now>=next_send:
                send(speed)
                next_send = now+.045
    finally:
        entry['stop'] = p.now()
        send(0.)
        try:
            p.service(service,p.SetBool.Request(data=False))
        finally:
            for _ in range(8):
                send(0.)
                p.spin(.05)
            p.spin(12.5)
            if turn:
                entry['heading'] = heading.history
                entry['controller'] = heading.version
                entry['zero_angle_deg'] = sign*math.degrees(yaw)
            if blocked is not None:
                np.save(root/'blocked.npy',np.array(blocked))
            entry['late_motion'] = late_motion(p.samples,entry['stop'],bias)
    check(entry['late_motion'] is None,'late motion after stop')
    if turn:
        entry['peak_odom_shift_m'] = max(math.hypot(row[2]-x0,row[3]-y0)
                                         for row in p.samples['odom'] if row[0]>=start)
        check(entry['peak_odom_shift_m']<TURN_DRIFT_M,'turn drift during settling')
    for stamp,_,rate in p.samples['imu'][index:]:
        check(0<stamp-last<=.15,'tail IMU gap')
        yaw += (stamp-last)*(rate-bias)
        last = stamp
    if turn:
        entry['settled_angle_deg'] = sign*math.degrees(yaw)
        entry['coast_deg'] = entry['settled_angle_deg']-entry['zero_angle_deg']
    static_check(p)
    for key,limit in [('odom',.15),('odom_combined',.15),('scan',.35)]:
        check(feedback_continuous(p.samples,key,start,entry['stop'],limit),
              'feedback gap '+key)
    check(all(10.8<r[2]<12.7 for r in p.samples['v'] if r[0]>=start),'voltage history')
    check(p.samples['map'][-1][0]>entry['stop']+1.,'no map update')
    if blocked is not None:
        raise ObstacleStop(f"obstacle at {entry['blocked']['distance']:.3f} m")
    entry['odom_end'] = p.samples['odom'][-1][2:5]
    return sign*math.degrees(yaw) if turn else relative_xy(*entry['odom_end'][:2],odom_start)[0]


class ObstacleStop(RuntimeError):
    """Raised before arming or after disabling and checking settling telemetry."""


def rescan(p, root, entry):
    start = p.now()
    previous = len(p.samples['scan'])
    p.spin(3.,lambda: (root/'STOP').exists())
    check(not (root/'STOP').exists(),'operator stop')
    static_check(p)
    scans = p.samples['scan'][previous:]
    check(len(scans)>=9 and all(0<b[0]-a[0]<=.35 for a,b in zip(scans,scans[1:])),
          'incomplete rescan')
    check(p.samples['map'][-1][0]>start,'no map during rescan')
    check(all(10.8<r[2]<12.7 for r in p.samples['v'] if r[0]>=start),'rescan voltage')
    entry['rescan'] = dict(scans=len(scans),rotation=rotation_space(p),
                           forward=min(r[2] for r in scans),map_stamp=p.samples['map'][-1][0])
    return entry['rescan']


def check_continuity(p):
    """Exercise real axis selection and TF without any motor enable request."""
    check(os.getenv('R550_PERSISTENT')=='1','persistent driver required')
    pub = p.n.create_publisher(p.Twist,p.topic,1)
    p.spin(3.)
    static_check(p)
    start = p.now()
    initial = position(p)
    records = p.report['axis_check'] = []
    for axis in ('forward','left','right','forward'):
        check(pub.get_subscription_count()==1,'missing driver')
        p.service('/ascend_r550_driver/select_'+axis,p.Trigger.Request())
        p.spin(3.)
        static_check(p)
        pose = position(p)
        check(math.dist(initial[:2],pose[:2])<.04 and
              abs(wrap(initial[2]-pose[2]))<.05,'stationary pose jump')
        peaks,healthy = feedback_window(p.samples,start,p.now())
        records.append(dict(axis=axis,pose=pose,peaks=peaks,healthy=healthy))
        print('disabled',records[-1],flush=True)
    check(records[-1]['healthy'],'axis feedback discontinuity')


def run(p,room=None):
    live = p.mode=='explore'
    continuous = room is not None and os.getenv('R550_PERSISTENT')=='1'
    p.report['persistent_driver'] = continuous
    measured = os.getenv('R550_WIDTH_24')=='1'
    forward_only = os.getenv('R550_FORWARD_ONLY')=='1'
    p.report.update(width_24_confirmed=measured,forward_only=forward_only)
    limit = int(sys.argv[5]) if live else 1
    radius = float(sys.argv[6] if live else sys.argv[4])
    root = Path(p.folder)
    pub = p.n.create_publisher(p.Twist,p.topic,1) if live else None
    origin = position(p)[:2]
    visits = []
    actions = p.report['actions'] = []
    maps = p.report['maps'] = []
    p.report.update(origin=origin,radius=radius,limit=limit,turn_clearance_m=TURN_CLEARANCE_M)

    def snapshot():
        maps.append(save_grid(p.last['map'],root,f'room{len(maps):03d}'))
        (root/'progress.json').write_text(json.dumps(dict(maps=maps,actions=actions)))

    snapshot()
    alternate = False
    with ThreadPoolExecutor(max_workers=1) as pool:
        for step in range(limit):
            if continuous:
                # Motor is disabled. Collect first, then drain any queued data.
                gc.collect()
            if getattr(p,'top',False):
                # Imports and writing PGM files can block this executor.
                # Drain outstanding callbacks before checking a stopped car.
                start = p.now()
                while True:
                    p.spin(.10)
                    end = p.now()
                    peaks,healthy = feedback_window(p.samples,end-2.,end)
                    check(not (root/'STOP').exists(),'operator stop')
                    if healthy:
                        break
                    check(end-start<6.,'stationary feedback timeout')
                p.report.setdefault('stationary_windows',[]).append(dict(wait=end-start,peak=peaks))
            static_check(p)
            before = position(p)
            check(math.dist(origin,before[:2])<=radius,'outside exploration radius')
            visits.append(before)
            fixed = step==0 and os.getenv('R550_FIRST_LEFT')=='1'
            def plan(required):
                task = pool.submit(select,p.last['map'],before,visits,origin,radius,
                                   required_action=required,measured_width=measured,
                                   forward_space=min(r[2] for r in p.samples['scan'][-9:]))
                p.spin(12.,task.done)
                check(task.done(),'planning timeout')
                return task.result()
            decision = (room.plan(before,origin,radius) if room else
                        plan('left' if fixed else 'forward' if alternate or forward_only else None))
            print('frontier',step,decision,flush=True)
            if decision is None:
                if room:
                    snapshot()
                    return
                p.report['termination'] = 'no safe alternate' if alternate else 'no reachable unvisited frontier'
                return
            axis = decision['action']
            check(not forward_only or axis=='forward','forward-only mode')
            entry = dict(decision=decision,before=before,rotation_space=rotation_space(p),
                         forward_space=p.samples['scan'][-1][2])
            actions.append(entry)
            if axis!='forward' and entry['rotation_space']<=TURN_CLEARANCE_M:
                np.save(root/'blocked.npy',np.asarray(p.raw_scans))
                entry['held'] = 'rotation blocked before enable'
                fresh = rescan(p,root,entry)
                snapshot()
                if room:
                    p.report['termination'] = 'rotation blocked'
                    return
                if fixed or fresh['forward']<.95:
                    p.report['termination'] = 'rotation blocked'
                    return
                # Both turn directions sweep the same disk. Require an
                # independently reachable forward frontier, never force a step.
                current = position(p)
                check(math.dist(current[:2],before[:2])<.04 and
                      abs(wrap(current[2]-before[2]))<.05,'pose changed during hold')
                before = current
                decision = plan('forward')
                if decision is None:
                    p.report['termination'] = 'no safe alternate'
                    return
                axis = decision['action']
                check(axis=='forward','unexpected alternate')
                entry = dict(decision=decision,before=before,rotation_space=rotation_space(p),
                             forward_space=min(r[2] for r in p.samples['scan'][-9:]))
                actions.append(entry)
            alternate = False
            if not live:
                try:
                    permit(p.samples['v'][-1][2],entry['forward_space'],entry['rotation_space'],axis)
                except RuntimeError as error:
                    p.report['termination'] = str(error)
                    print('preview blocked',error,flush=True)
                    return
                if axis=='forward':
                    entry['path'] = p.navigate()
                p.report['termination'] = 'preview'
                return
            if not step and os.getenv('R550_FIRST_LEFT')=='1':
                check(axis=='left','first action changed')
            check(not (root/'STOP').exists(),'operator stop')
            permit(p.samples['v'][-1][2],entry['forward_space'],entry['rotation_space'],axis)
            check(not (len(actions)>4 and all(a['decision']['action']!='forward'
                                              for a in actions[-5:])), 'rotation loop')
            if continuous:
                p.service('/ascend_r550_driver/select_'+axis,p.Trigger.Request())
            else:
                request_driver(axis)
            switched = p.now()
            if not continuous:
                p.spin(5.)
            def fresh_window():
                for key in ('odom','imu'):
                    rows = p.samples[key][-40:]
                    if (len(rows)<40 or rows[0][0]<=switched or
                            any(not 0<b[0]-a[0]<=.15 for a,b in zip(rows,rows[1:]))):
                        return False
                return True
            p.spin(5.,fresh_window)
            check(fresh_window(),'new driver not ready')
            static_check(p)
            current = position(p)
            check(math.dist(current[:2],before[:2])<.04 and
                  abs(wrap(current[2]-before[2]))<.05,'pose jumped on axis selection')
            if axis=='forward':
                entry['path'] = p.navigate()
                check(forward_clear(p.last['map'],position(p),measured),'updated forward footprint blocked')
                dest = (current[0]+STEP*math.cos(current[2]),current[1]+STEP*math.sin(current[2]))
                check(math.dist(origin,dest)+.25<=radius+.001,'boundary')
            try:
                if room and room.pending:
                    # The driver has not been enabled. Never run a stale
                    # segment. Validate the new goal against the current pose.
                    entry['superseded'] = decision
                    decision = room.plan(position(p),origin,radius)
                    if decision is None:
                        return
                    if decision['action']!=axis or room.pending:
                        entry['held'] = 'replan before enable'
                        continue
                    entry['decision'] = decision
                    # Planner callbacks may queue odometry. Require a full
                    # fresh window after planning, still with motors disabled.
                    switched = p.now()
                    p.spin(5.,fresh_window)
                    check(fresh_window(),'no fresh feedback after frontier update')
                    static_check(p)
                    updated = position(p)
                    check(math.dist(current[:2],updated[:2])<.04 and
                          abs(wrap(updated[2]-current[2]))<.05,'pose jumped on replan')
                    if axis=='forward':
                        check(forward_clear(p.last['map'],updated,measured),'replanned footprint blocked')
                    if room.pending:
                        entry['held'] = 'frontier updated while settling'
                        continue
                entry['grid_before'] = grid_digest(p.last['map'])
                entry['measured'] = execute(p,pub,axis,entry,root,room) if room else execute(p,pub,axis,entry,root)
                entry['after'] = position(p)
                entry['grid_after'] = grid_digest(p.last['map'])
                if axis != 'forward':
                    check(entry['grid_before'] != entry['grid_after'],'unchanged grid after turn')
                if room is not None and axis != 'forward':
                    yaw = verify_room_turn(axis,current,entry['after'],entry['measured'])
                    entry['slam_turn_deg'] = yaw
                    if entry.get('turn_stalled') or min(yaw,entry['measured'])<=85:
                        entry['replan_from_partial_turn'] = True
                        entry['verified'] = False
                        print('partial turn, replanning',axis,entry['measured'],yaw,flush=True)
                        continue
                check(verify_step(axis,current,entry['after'],entry['measured']),
                      'motion and localization mismatch')
                entry['verified'] = True
            except ObstacleStop:
                fresh = rescan(p,root,entry)
                if room or fixed or axis=='forward' or fresh['forward']<.95:
                    p.report['termination'] = 'obstacle stop'
                    return
                alternate = True
                continue
            finally:
                snapshot()
            print('settled',axis,entry['measured'],maps[-1],flush=True)
    p.report['termination'] = 'action budget'
