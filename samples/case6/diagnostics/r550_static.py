"""Static ROS sampler. Run the parent from the board's ascend environment."""
import json
import argparse
import math
import os
from pathlib import Path
import statistics
from functools import partial
import subprocess
import sys
import time

CASE = Path(__file__).resolve().parents[1]
ROOT = Path('/home/HwHiAiUser/Ascend310B/samples/case6')
REPORTS = CASE / 'docs/evidence/8T/static'


def sample(seconds):
    import rclpy
    from nav_msgs.msg import Odometry, OccupancyGrid
    from sensor_msgs.msg import Imu, LaserScan
    from std_msgs.msg import Float32
    from tf2_msgs.msg import TFMessage
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    rclpy.init()
    node = rclpy.create_node('case6_static_observer')
    qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT)
    latch = QoSProfile(depth=30, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    events = {}
    sources = {}
    transforms = {}

    def tf(m):
        for f in m.transforms:
            k = f.header.frame_id + '>' + f.child_frame_id
            sources[k] = sources.get(k, 0) + 1
            p, q = f.transform.translation, f.transform.rotation
            transforms[k] = (p.x, p.y, 2*math.atan2(q.z, q.w))

    def receive(name, m):
        now = time.monotonic()
        age = None
        if hasattr(m, 'header'):
            age = time.time()-m.header.stamp.sec-m.header.stamp.nanosec*1e-9
        if name == '/PowerVoltage':
            values = [m.data]
        elif name == '/imu/data_raw':
            values = [m.angular_velocity.z]
        elif name.startswith('/odom'):
            v, p = m.twist.twist, m.pose.pose
            values = [v.linear.x, v.angular.z, p.position.x, p.position.y,
                      2*math.atan2(p.orientation.z, p.orientation.w)]
        elif name == '/scan':
            pts = [(m.angle_min+i*m.angle_increment, d) for i,d in enumerate(m.ranges)
                   if math.isfinite(d) and m.range_min <= d <= m.range_max]
            values = [len(m.ranges), len(pts), m.header.frame_id]
            for side in (1,-1):
                values.append(min((d for a,d in pts if .10 < a*side < .62), default=None))
        else:
            w = m.info.width
            values = [w, m.info.height, m.info.resolution, m.data.count(100), m.data.count(-1)]
            if name == '/costmap/costmap':
                dx = m.info.origin.position.x
                dy = m.info.origin.position.y
                pts = [(dx+(i%w+.5)*m.info.resolution,dy+(i//w+.5)*m.info.resolution)
                       for i,v in enumerate(m.data) if v == 100]
                # Transform occupied cell centres to the laser plane of a stationary robot.
                chain = ('map>odom_combined', 'odom_combined>base_footprint', 'base_footprint>laser')
                if m.header.frame_id == 'map' and all(k in transforms for k in chain):
                    for k in chain:
                        tx, ty, yaw = transforms[k]
                        c, s = math.cos(yaw), math.sin(yaw)
                        pts = [(c*(x-tx)+s*(y-ty), c*(y-ty)-s*(x-tx)) for x,y in pts]
                    for side in (1,-1):
                        values.append(min((math.hypot(x,y) for x,y in pts
                                           if .10 < side*math.atan2(y,x) < .62), default=None))
                else:
                    values.extend([None, None])
        events.setdefault(name, []).append([now,age,*values])
    for topic, typ in [('/PowerVoltage',Float32),('/odom',Odometry),('/odom_combined',Odometry),
                       ('/scan',LaserScan),('/imu/data_raw',Imu),('/map',OccupancyGrid),
                       ('/costmap/costmap',OccupancyGrid)]:
        node.create_subscription(typ, topic, partial(receive, topic), latch if topic == '/map' else qos)
    node.create_subscription(TFMessage,'/tf',tf,QoSProfile(depth=40))
    node.create_subscription(TFMessage,'/tf_static',tf,latch)
    start = time.monotonic()+5
    cleared = False
    pubs = 0
    next_check = start
    while time.monotonic()<start+seconds:
        if time.monotonic() >= start and not cleared:
            events.clear()
            print('READY', file=sys.stderr, flush=True)
            cleared = True
        if time.monotonic() >= next_check:
            pubs = max(pubs, sum(node.count_publishers(t) for t in ('/cmd_vel','/static_check/unused_velocity')))
            next_check += 1
        rclpy.spin_once(node, timeout_sec=.025)
    publishers = {t: [p.node_name for p in node.get_publishers_info_by_topic(t)]
                  for t in ('/tf', '/tf_static')}
    print(json.dumps(dict(events=events, start=start, seconds=seconds, pubs=pubs,
                          tf=sources, transforms=transforms, publishers=publishers, ros=sys.version.split()[0]),
                     allow_nan=False))
    node.destroy_node()
    rclpy.shutdown()


def summary(data):
    result = {}
    for key, rows in data['events'].items():
        t = [data['start']] + [r[0] for r in rows] + [data['start']+data['seconds']]
        ages = sorted(r[1] for r in rows if r[1] is not None)
        result[key] = [len(rows), round(max(b-a for a,b in zip(t,t[1:]))*1000,1),
                       round(ages[int(.95*len(ages))]*1000,1) if ages else None]
        if key.startswith('/odom') or key == '/imu/data_raw':
            result[key].append([round(max(map(abs,v)),6) for v in list(zip(*rows))[2:]])
        elif key == '/PowerVoltage':
            result[key].append(round(statistics.mean(r[2] for r in rows),3))
        else:
            result[key].append(rows[-1][2:])
    return result


def review(data):
    """Report missing data and timing faults without claiming field acceptance."""
    metrics = summary(data)
    issues = []
    for name in ('/PowerVoltage', '/scan', '/odom', '/imu/data_raw', '/odom_combined',
                 '/map', '/costmap/costmap'):
        if name not in metrics:
            issues.append('missing ' + name)
        elif name in ('/odom', '/imu/data_raw', '/odom_combined') and metrics[name][1] > 150:
            issues.append('gap >150 ms ' + name)
    if data['pubs']:
        issues.append('velocity publisher present')
    for edge in ('map>odom_combined', 'odom_combined>base_footprint', 'base_footprint>laser'):
        if not data['tf'].get(edge):
            issues.append('missing ' + edge)
    imu = data['events'].get('/imu/data_raw', [])
    odom = data['events'].get('/odom_combined', [])
    yaw = math.degrees(sum(math.remainder(b[-1]-a[-1], math.tau)
                           for a,b in zip(odom, odom[1:])))
    return dict(metrics=metrics, issues=issues, yaw_change_deg=round(yaw, 4) if odom else None,
                gyro_mean=statistics.mean(r[2] for r in imu) if imu else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seconds', nargs='?', type=int, default=60)
    parser.add_argument('--read', type=Path, help='offline report only')
    args = parser.parse_args()
    if args.read:
        print(json.dumps(review(json.loads(args.read.read_text(encoding='utf-8')))))
        return
    if CASE != ROOT or REPORTS.resolve(strict=True) != REPORTS or os.getenv('CONDA_DEFAULT_ENV') != 'ascend':
        raise SystemExit('verified 8T case directory and ascend required')
    seconds = args.seconds
    if not 5 <= seconds <= 180:
        raise SystemExit('5..180 seconds')
    path = REPORTS / ('stationary-' + str(time.time_ns()) + '.json')
    env = dict(PATH='/usr/bin:/bin', HOME=os.environ['HOME'], LANG='C.UTF-8',
               ROS_LOG_DIR=str(REPORTS/'log'), ROS_DOMAIN_ID='46', ROS_LOCALHOST_ONLY='1',
               PYTHONNOUSERSITE='1', OPENBLAS_NUM_THREADS='1')
    raw = subprocess.check_output(['/bin/bash','-ec',
        'source /opt/ros/humble/setup.bash && exec /usr/bin/python3 -B "$1" --ros "$2"',
        'ros',str(Path(__file__).resolve()),str(seconds)], env=env, timeout=seconds+35)
    data = json.loads(raw)
    data['parent'] = sys.version.split()[0]
    with path.open('x') as f:
        json.dump(data,f)
    print(path.name, data['parent'], data['ros'], data['pubs'], data['tf'], data['publishers'])
    print(json.dumps(review(data)))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--ros']:
        sample(int(sys.argv[2]))
    else:
        main()
