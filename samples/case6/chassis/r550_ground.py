"""Single supervised R550 ground trial. No retries, no unattended sequence."""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

import numpy as np
from chassis.r550_heading import Heading

CASE = Path(__file__).resolve().parents[1]
ROOT = CASE / 'docs/evidence/8T/driver/e-stage'
EXE = CASE / 'ros2/install/ascend_r550_driver/lib/ascend_r550_driver/r550_driver'
ATLAS = Path('/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/install')
PORT = '/dev/wheeltec_controller'
LASER = '/dev/wheeltec_lidar'
OFFSET = .121
now = time.monotonic


def check(condition, why):
    if not condition:
        raise RuntimeError(why)


def points(row, angles):
    r = np.asarray(row)
    good = np.isfinite(r) & (r > .15) & (r < 20)
    return np.column_stack((r[good]*np.cos(angles[good])+OFFSET, r[good]*np.sin(angles[good])))


def clearance(rows, angles, turn, rear_screen=False):
    # Rear chassis returns verified for this setup only. Keep the forward corridor intact.
    p = points(np.median(rows, axis=0), angles)
    check(len(p) >= 200, 'insufficient scan')
    x, y = p.T
    bearing = np.arctan2(y, x-OFFSET)
    radius = np.hypot(x, y)
    # Repeatable self-echo sectors on this chassis, observed before and after
    # translating 65 cm. These sectors need independent visual supervision.
    degrees = np.degrees(bearing)
    body = np.zeros(len(radius), dtype=bool)
    for lower, upper in [(-180, -150), (-145, -125), (-121, -103),
                         (79, 97), (103, 117), (124, 141), (150, 180)]:
        body |= (degrees >= lower) & (degrees <= upper) & (radius < .50)
    if turn and rear_screen:
        # Factory rear blind sector. Requires an independent on-site observer.
        body |= (abs(degrees) >= 110) & (radius < .50)
    ahead = x[(x > OFFSET) & (abs(y) <= .30) & ~body]
    check(len(ahead) >= 5, 'no forward reference')
    if not turn:
        return float(ahead.min()-OFFSET)
    return float(radius[~body].min())


def register(before, after, angles, seed):
    """Trimmed nearest-neighbour rigid registration, coordinates at wheel axle."""
    from scipy.spatial import cKDTree
    def cloud(rows):
        p = points(np.median(rows, axis=0), angles)
        return p[(np.linalg.norm(p, axis=1) > .54) & (np.linalg.norm(p, axis=1) < 6)]
    ref, src = cloud(before), cloud(after)
    check(min(len(ref), len(src)) >= 120, 'poor laser coverage')
    tree = cKDTree(ref)
    def solve(initial):
        x, y, yaw = initial
        for _ in range(45):
            c, s = math.cos(yaw), math.sin(yaw)
            q = src @ np.array([[c, s], [-s, c]]) + [x, y]
            dist, ids = tree.query(q)
            keep = dist <= min(.23, max(.025, np.quantile(dist, .68)))
            if keep.sum() < 80:
                return None
            a, b = q[keep], ref[ids[keep]]
            ac, bc = a.mean(axis=0), b.mean(axis=0)
            m = (a-ac).T @ (b-bc)
            dyaw = math.atan2(m[0, 1]-m[1, 0], m.trace())
            c, s = math.cos(dyaw), math.sin(dyaw)
            x, y = (np.array([x, y])-ac) @ np.array([[c, s], [-s, c]]) + bc
            yaw += dyaw
            if abs(dyaw) < 1e-6 and np.linalg.norm(ac-bc) < 1e-5:
                break
        return dict(x=float(x), y=float(y), deg=math.degrees(yaw),
                    median_m=float(np.median(dist)), fraction=float(np.mean(dist < .05)))
    fits = [solve(np.asarray(seed)+d) for d in ([0,0,0],[.04,0,.04],[-.04,0,-.04])]
    valid = [f for f in fits if f]
    check(valid, 'no scan alignment')
    best = min(valid, key=lambda f: f['median_m'])
    best['spread_deg'] = float(np.ptp([f['deg'] for f in valid]))
    best['spread_x'] = float(np.ptp([f['x'] for f in valid]))
    best['usable'] = (len(valid) == 3 and best['fraction'] > .5 and best['median_m'] < .04
                      and best['spread_deg'] < 3 and best['spread_x'] < .04)
    return best


def observe(folder, action, topic, advance, already, rear_screen, closed=False):
    import rclpy
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import Imu, LaserScan
    from std_msgs.msg import Float32
    from std_srvs.srv import SetBool
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.signals import SignalHandlerOptions
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node('r550_ground_observer')
    turn = action.startswith(('left', 'right'))
    sign = -1 if action.startswith('right') else 1
    check(sign == 1 or closed, 'right turn requires heading loop')
    drive = action != 'static'
    od, imu, volts, scans, times, sent = [], [], [], [], [], []
    angles = None
    data = dict(action=action, odom=od, imu=imu, volts=volts, sent=sent, advance=advance,
                already=already, rear_screen=rear_screen)

    def stamp(m):
        return m.header.stamp.sec + m.header.stamp.nanosec * 1e-9

    def scan(m):
        nonlocal angles
        angles = m.angle_min+np.arange(len(m.ranges))*m.angle_increment
        r = np.asarray(m.ranges, dtype=np.float32)
        r[~np.isfinite(r) | (r < .15)] = 100.
        scans.append(r)
        times.append((now(), stamp(m)))

    def odom(m):
        p, v = m.pose.pose, m.twist.twist
        od.append([now(), stamp(m), p.position.x, p.position.y, v.linear.x, v.angular.z])

    node.create_subscription(Odometry, '/odom', odom, 5)
    node.create_subscription(Imu, '/imu/data_raw',
        lambda m: imu.append([now(), stamp(m), m.angular_velocity.z]), qos_profile_sensor_data)
    node.create_subscription(Float32, '/PowerVoltage', lambda m: volts.append([now(), m.data]), 5)
    node.create_subscription(LaserScan, '/scan', scan, qos_profile_sensor_data)
    if drive:
        pub = node.create_publisher(Twist, topic, 1)
        service = node.create_client(SetBool, '/ascend_r550_driver/enable')

    def spin(dt):
        until = now()+dt
        while now() < until:
            rclpy.spin_once(node, timeout_sec=.004)

    def switch(value):
        result = service.call_async(SetBool.Request(data=value))
        until = now()+.7
        while not result.done() and now() < until:
            spin(.008)
        check(result.done() and result.result().success, 'enable/disable failed')

    def send(v):
        msg = Twist()
        if turn:
            v *= sign
            msg.angular.z = v
        else:
            msg.linear.x = v
        pub.publish(msg)
        sent.append([now(), v])

    def fresh():
        t = now()
        for rows, limit in ((od, .15), (imu, .15), (times, .35)):
            check(t-rows[-1][0] < limit and -.05 < time.time()-rows[-1][1] < limit, 'feedback age')
        check(t-volts[-1][0] < 1.5 and 10.8 < volts[-1][1] < 12.7, 'voltage')
        if drive:
            check(pub.get_subscription_count() == node.count_publishers(topic) == 1,
                  'control source changed')

    try:
        spin(5)
        for key in ('/odom', '/imu/data_raw', '/scan', '/PowerVoltage'):
            check(node.count_publishers(key) == 1, 'nonunique or missing '+key)
        check(not node.count_publishers('/cmd_vel'), 'another velocity source')
        check(len(od) >= 40 and len(imu) >= 40 and len(scans) >= 12 and volts, 'warmup')
        fresh()
        bias = statistics.mean(r[2] for r in imu[-40:])
        check(abs(bias) < .01 and max(abs(r[2]) for r in imu[-40:]) < .04, 'gyro baseline')
        check(all(abs(r[4]) <= .005 and abs(r[5]) <= .02 for r in od[-40:]), 'stationary')
        space = clearance(scans[-9:], angles, turn, rear_screen)
        data.update(bias=bias, clearance=space, initial_scans=len(scans))
        print('preflight', action, 'gz', bias, 'V', volts[-1][1], 'clearance', space, flush=True)
        if not drive:
            print('turn clearance', clearance(scans[-9:], angles, True, rear_screen), flush=True)
            return
        check(space >= (.42 if turn else .95), 'initial clearance')
        check(service.wait_for_service(timeout_sec=1), 'enable service')
        target = dict(brake=.105, straight=.5, left90=90., left180=180.,
                      right40=40., right90=90., right180=180.)[action]
        data['target'] = target
        loop = Heading(target, right=sign < 0) if closed else None
        if loop:
            data.update(profile=loop.version, heading=loop.history)
        fault = None
        try:
            switch(True)
            for _ in range(3):
                send(0.)
                spin(.042)
            fresh()
            start = now()
            if loop:
                index = len(imu)
                speed = .4
                changed = False
            data['start'] = start
            start_x = od[-1][2]
            next_send = start
            last_scan = 0
            moving = False
            while True:
                fresh()
                elapsed = now()-start
                x = od[-1][2]-start_x
                v, w = od[-1][4:6]
                yaw = integrate(imu, start, now(), 2, bias)
                gz = imu[-1][2]-bias
                if len(scans) != last_scan:
                    last_scan = len(scans)
                    gap = clearance(scans[-3:], angles, turn, rear_screen)
                    check(gap > (.42 if turn else .40), 'obstacle')
                if turn:
                    yaw, gz = sign*yaw, sign*gz
                    check(abs(v) < .09 and -.25 < gz < 1.65 and abs(w) < 1.8, 'turn feedback')
                    check(abs(x) < .12 and yaw > -.08, 'unexpected turn displacement')
                    moving |= yaw > .015
                    check(moving or elapsed < 5., 'turn onset')
                    check(elapsed < (15 if loop or target == 180 else 10), 'turn time')
                    if loop:
                        while index < len(imu):
                            t, stamp_imu, g = imu[index]
                            prev = speed
                            speed = loop.update(stamp_imu, sign*math.degrees(integrate(imu, start, t, 2, bias)), sign*(g-bias))
                            changed |= speed != prev
                            index += 1
                        if loop.stopped:
                            break
                        if changed:
                            next_send = 0
                            changed = False
                    elif math.degrees(yaw) >= target-already-advance:
                        break
                else:
                    check(-.025 < v < .20 and abs(w) < .8 and abs(gz) < .65, 'linear feedback')
                    check(abs(yaw) < .18 and abs(od[-1][3]) < .10, 'heading drift')
                    moving |= x > .004
                    check(moving or elapsed < 2.5, 'forward onset')
                    check(elapsed < (4 if action == 'brake' else 8), 'drive time')
                    if x >= target-advance:
                        break
                if now() >= next_send:
                    send(speed if loop else (.4 if turn else .1))
                    next_send = now()+.08
                spin(.009)
        except BaseException as exc:
            fault = repr(exc)
        finally:
            data['stop'] = now()
            send(0.)
            try:
                switch(False)
            except Exception as exc:
                fault = fault or repr(exc)
            for _ in range(12):
                send(0.)
                spin(.05)
            print('stop', action, fault, flush=True)
            spin(12.2)
            data['fault'] = fault
            if loop and any(abs(r[4]) > .005 or abs(r[5]) > .02 for r in od[-40:]):
                data['extended_observation'] = True
                spin(3.)
            data['stationary'] = (now()-od[-1][0] < .15 and now()-imu[-1][0] < .15
                and all(abs(r[4]) <= .005 and abs(r[5]) <= .02 for r in od[-40:])
                and all(abs(r[2]-bias) < .035 for r in imu[-40:]))
    finally:
        (folder/'trace.json').write_text(json.dumps(data, allow_nan=False))
        if scans:
            np.savez_compressed(folder/'scan.npz', ranges=scans, times=times, angles=angles)
        node.destroy_node()
        rclpy.try_shutdown()


def integrate(rows, begin, end, col, bias=0.):
    return sum((b[col]-bias)*(b[0]-a[0]) for a,b in zip(rows, rows[1:])
               if begin < b[0] <= end)


def signed_word(raw):
    """control.cpp logs the two transmitted bytes as an unsigned word."""
    value = int(raw)
    check(0 <= value <= 65535, 'invalid command word')
    return value if value < 32768 else value - 65536


def summarize(folder):
    data = json.loads((folder/'trace.json').read_text())
    scan = np.load(folder/'scan.npz')
    ranges, angles = scan['ranges'], scan['angles']
    initial = data['initial_scans']
    before = ranges[initial-9:initial]
    if not data['sent']:
        print(register(before[:4], before[-4:], angles, [0, 0, 0]))
        return
    od, imu = data['odom'], data['imu']
    logs = (folder/'driver.log').read_text().splitlines()
    tx = [(int(t)*1e-9, signed_word(x), signed_word(z)) for _, t, x, z in
          (line.split() for line in logs if line.startswith('tx '))]
    active = [t for t, x, z in tx if x or z]
    print('fault', data.get('fault'), 'stationary', data['stationary'], 'writes', len(active))
    if not active:
        raise RuntimeError('no nonzero writes')
    first = active[0]
    zero = next(t for t, x, z in tx if t > first and not (x or z))
    check(active[-1] < zero, 'nonzero resumed')
    last = od[-1][0]
    bias = data['bias']
    yaw = integrate(imu, first, last, 2, bias)
    yaw_stop = integrate(imu, first, zero, 2, bias)
    base = [r for r in od if r[0] <= first][-1]
    at_stop = [r for r in od if r[0] <= zero][-1]
    dx, dy = od[-1][2]-base[2], od[-1][3]-base[3]
    turn = data['action'].startswith(('left', 'right'))
    sign = -1 if data['action'].startswith('right') else 1
    if turn:
        check(all(x == 0 and 0 <= sign*z <= 400 for _, x, z in tx), 'wrong axis')
    motion = [t for t, _, _, _, v, w in od if t >= first and abs(v)+.08*abs(w) > .005]
    check(motion, 'no wheel onset')
    angular = [t for t, _, g in imu if t >= first and abs(g-bias) > .035]
    match = register(before, ranges[-9:], angles, [dx, dy, yaw])
    result = dict(action=data['action'], target=data['target'], fault=data['fault'],
                  stationary=data['stationary'], gyro_deg=math.degrees(yaw),
                  gyro_at_zero=math.degrees(yaw_stop), gyro_tail=math.degrees(yaw-yaw_stop),
                  gyro_peak=max(abs(g-bias) for _,_,g in imu),
                  odom_deg=math.degrees(integrate(od, first, last, 5)),
                  odom_x=dx, odom_y=dy, odom_at_zero=at_stop[2]-base[2],
                  brake_m=od[-1][2]-at_stop[2], laser=match,
                  tx_seconds=zero-first, zero_latency=zero-data['stop'],
                  onset=motion[0]-first, last_wheel=motion[-1]-zero,
                  last_gyro=angular[-1]-zero if angular else None,
                  min_volts=min(r[1] for r in data['volts']),
                  max_gap=max(b[0]-a[0] for a,b in zip(od,od[1:]) if a[0]>=first),
                  scan_gap=float(np.diff(scan['times'][:,0])[initial:].max()),
                  rejects=sum(first<=int(l.split()[1])*1e-9<=last for l in logs if l.startswith('rejected ')))
    if not turn:
        result['brake_path_m'] = integrate(od, zero, last, 4)
        result['vx_at_zero'] = at_stop[4]
    if data.get('profile'):
        result['profile'] = data['profile']
        result['error_deg'] = sign*result['gyro_deg']-data['target']
        result['stages'] = list(dict.fromkeys(r[6] for r in data['heading']))
        result['within_5_deg'] = abs(result['error_deg']) < 5
    (folder/'summary.json').write_text(json.dumps(result, allow_nan=False))
    print(json.dumps(result), flush=True)
    check(not result['fault'] and result['stationary'] and result['max_gap'] <= .15
          and result['scan_gap'] <= .35 and not result['rejects'], 'review required')


def run(action, advance, already, rear_screen, closed=False):
    check(CASE == Path('/home/HwHiAiUser/Ascend310B/samples/case6') and
          os.getenv('CONDA_DEFAULT_ENV') == 'ascend' and ROOT.resolve(strict=True) == ROOT,
          'dedicated R550 board only')
    for device, serial in [(PORT,'0002'), (LASER,'0001')]:
        name = Path(device).resolve(strict=True).name
        check((Path('/sys/class/tty')/name/'device/../serial').read_text().strip() == serial,
              'device identity')
        check(subprocess.run(['fuser', device]).returncode == 1, 'device occupied')
    folder = ROOT / (time.strftime('%Y%m%d-%H%M%S-')+action)
    folder.mkdir()
    print(folder, flush=True)
    drive = action != 'static'
    env = dict(HOME=os.environ['HOME'], PATH='/usr/bin:/bin', ROS_DOMAIN_ID='88',
               ROS_LOCALHOST_ONLY='1', ROS_LOG_DIR=str(folder/'ros'), PYTHONNOUSERSITE='1',
               PYTHONDONTWRITEBYTECODE='1', OPENBLAS_NUM_THREADS='1')
    shell = ['bash','-ec','source /opt/ros/humble/setup.bash && exec "$@"','ros']
    topic = '/case6_calibration/goal_'+str(os.getpid())
    args = [str(EXE),'--ros-args','-p','port:='+PORT,'-r','/cmd_vel:='+topic]
    if drive:
        axis = 'left' if action.startswith('left') else 'right' if action.startswith('right') else 'forward'
        args += ['-p', 'calibration_axis:='+axis]
    lidar = ATLAS/'lslidar_driver'
    with (folder/'driver.log').open('x') as log, (folder/'laser.log').open('x') as out:
        sensor = subprocess.Popen(['bash','-ec','source "$1/setup.bash"; shift; exec "$@"',
            'laser',str(ATLAS),str(lidar/'lib/lslidar_driver/lslidar_driver_node'),'--ros-args',
            '-r','__ns:=/x10','-r','__node:=lslidar_driver_node','--params-file',
            str(lidar/'share/lslidar_driver/config/lslidar_x10.yaml')],
            env=env, stdout=out, stderr=subprocess.STDOUT)
        try:
            driver = subprocess.Popen(shell+args, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                subprocess.run(shell+['/usr/bin/python3','-Bu','-c',
                    'from chassis.r550_ground import observe,Path,sys; '
                    'observe(Path(sys.argv[1]),sys.argv[2],sys.argv[3],float(sys.argv[4]),'
                    'float(sys.argv[5]),sys.argv[6]=="1",sys.argv[7]=="1")',
                    str(folder),action,topic,str(advance),str(already),str(int(rear_screen)),str(int(closed))],
                    env=env, timeout=48, check=True)
            finally:
                if driver.poll() is None:
                    driver.send_signal(signal.SIGINT)
                check(driver.wait(timeout=5) == 0, 'driver failed')
        finally:
            if sensor.poll() is None:
                sensor.send_signal(signal.SIGINT)
            sensor.wait(timeout=5)
    check(subprocess.run(['fuser',PORT,LASER]).returncode == 1, 'port not released')
    summarize(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['static','brake','straight','left90','left180','right40','right90','right180'])
    parser.add_argument('--advance', type=float, default=0.)
    parser.add_argument('--already-deg', type=float, default=0.)
    parser.add_argument('--rear-visually-cleared', action='store_true')
    parser.add_argument('--closed-loop', action='store_true')
    args = parser.parse_args()
    upper = dict(static=0, brake=0, straight=.15, left90=75, left180=75, right40=0, right90=0, right180=0)
    check(args.action != 'right40' or args.rear_visually_cleared, 'verify swept area before right40')
    check(0 <= args.advance <= upper[args.action], 'invalid stop compensation')
    if args.action.startswith('left'):
        check(0 <= args.already_deg <= float(args.action[4:])-args.advance-2, 'invalid remainder')
    else:
        check(args.already_deg == 0, 'angle only for turns')
    check(not args.action.startswith('right') or args.closed_loop, 'right requires --closed-loop')
    check(not args.closed_loop or (args.action.startswith(('left', 'right')) and
          args.advance == args.already_deg == 0), 'closed loop requires an independent turn')
    run(args.action, args.advance, args.already_deg, args.rear_visually_cleared, args.closed_loop)
