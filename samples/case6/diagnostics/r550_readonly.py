"""C 阶段静止采集。父进程使用 ascend，Humble 子进程只订阅，驱动只读。"""
import json
import math
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import sys
import time

CASE = Path(__file__).resolve().parents[1]
PACKAGE = 'ascend_r550_driver'
PREFIX = CASE / 'ros2/install' / PACKAGE
DEVICE = Path('/dev/wheeltec_controller')


def observe():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import Imu
    from std_msgs.msg import Float32
    from sensor_msgs.msg import BatteryState

    rclpy.init()
    node = rclpy.create_node('r550_readonly_observer')
    data = dict(odom=[], imu=[], battery=[], voltage=[])
    topics = ['/odom', '/imu/data_raw', '/battery_state', '/PowerVoltage']

    def record(name, msg):
        stamp = msg.header.stamp
        values = [time.monotonic_ns(), stamp.sec * 10**9 + stamp.nanosec]
        if name == 'odom':
            if msg.header.frame_id != 'odom' or msg.child_frame_id != 'base_footprint':
                raise ValueError('odom frame')
            p, v = msg.pose.pose, msg.twist.twist
            values.extend([p.position.x, p.position.y, p.orientation.z, p.orientation.w,
                           v.linear.x, v.angular.z])
        else:
            if msg.header.frame_id != 'gyro_link' or msg.orientation_covariance[0] != -1:
                raise ValueError('imu frame or orientation')
            a, g = msg.linear_acceleration, msg.angular_velocity
            values.extend([a.x, a.y, a.z, g.x, g.y, g.z])
        data[name].append(values)

    node.create_subscription(Odometry, topics[0], lambda m: record('odom', m), 10)
    node.create_subscription(Imu, topics[1], lambda m: record('imu', m), qos_profile_sensor_data)
    node.create_subscription(BatteryState, topics[2], lambda m: data['battery'].append(m.voltage), 5)
    node.create_subscription(Float32, topics[3], lambda m: data['voltage'].append(m.data), 5)

    def collect(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=.02)

    try:
        collect(5)
        qos = {}
        for topic in topics:
            pubs = node.get_publishers_info_by_topic(topic)
            if len(pubs) != 1 or pubs[0].node_name != PACKAGE:
                raise RuntimeError(f'{topic} publishers={len(pubs)}')
            qos[topic] = pubs[0].qos_profile.reliability.name
        if not all(data.values()):
            raise RuntimeError('missing feedback during warmup')
        for rows in data.values():
            rows.clear()
        begin = time.monotonic_ns()
        collect(60.3)
        print(json.dumps(dict(**data, begin=begin, qos=qos), allow_nan=False))
    finally:
        node.destroy_node()
        rclpy.shutdown()


def summarize(folder):
    data = json.loads((folder / 'topics.json').read_text())
    log = (folder / 'driver.log').read_text().splitlines()
    counters = dict((k, int(v)) for k, v in re.findall(r'(\w+)=(\d+)', log[-1]))
    raw = [line.split()[1:] for line in log if line.startswith('sample ')]
    frames = [r for r in raw if data['begin'] <= int(r[1]) < data['begin'] + 60_000_000_000]
    stamps = [int(r[0]) for r in frames]
    phases = {name: [0, 0] for name in ('warmup', 'window', 'after')}
    for line in log:
        if line.startswith('rejected '):
            at, bcc, tail = map(int, line.split()[1:])
            phase = ('warmup' if at < data['begin'] else
                     'window' if at < data['begin'] + 60_000_000_000 else 'after')
            phases[phase][0] += bcc
            phases[phase][1] += tail
    if [sum(v[i] for v in phases.values()) for i in range(2)] != [
            counters['bad_bcc'], counters['bad_tail']]:
        raise RuntimeError('unaccounted parser failures')

    def gap(ns):
        return max(b-a for a, b in zip(ns, ns[1:])) / 1e6

    result = dict(counters=counters, rejected_bcc_tail=phases, qos=data['qos'], frames=len(frames),
                  gap_ms=gap([data['begin']] + [int(r[1]) for r in frames] +
                             [data['begin'] + 60_000_000_000]),
                  flags=sorted(set(int(r[2]) for r in frames)),
                  volts=statistics.mean(float(r[3]) for r in frames),
                  max_vy=max(abs(float(r[4])) for r in frames))
    accepted = (1140 <= len(frames) <= 1260 and result['gap_ms'] <= 150
                and phases['window'] == phases['after'] == [0, 0]
                and counters['valid'] == len(raw) and result['flags'] == [0]
                and all(b > a for a, b in zip(stamps, stamps[1:])))
    wanted = set(stamps)
    for key in ('odom', 'imu'):
        rows = [r for r in data[key] if r[1] in wanted]
        result[key] = dict(count=len(rows), hz=len(rows)/60, rx_gap_ms=gap([r[0] for r in rows]),
                           matched=[r[1] for r in rows] == stamps)
        accepted &= result[key]['matched']
        if key == 'imu':
            gz = [r[-1] for r in rows]
            result.update(gz_mean=statistics.mean(gz), gz_std=statistics.pstdev(gz),
                          accel_mean=[statistics.mean(r[i] for r in rows) for i in (2, 3, 4)])
        else:
            result.update(max_vx=max(abs(r[-2]) for r in rows), max_wz=max(abs(r[-1]) for r in rows),
                          last_pose=rows[-1][2:6])
    result['gravity'] = math.hypot(*result['accel_mean'])
    result['pass'] = bool(accepted and abs(result['gz_mean']) < .01 and
                          result['max_vx'] == result['max_wz'] == result['max_vy'] == 0
                          and result['accel_mean'][2] > 0 and 9 < result['gravity'] < 11
                          and data['battery'] and data['voltage'])
    report = json.dumps(result, ensure_ascii=False, allow_nan=False)
    (folder / 'summary.json').write_text(report + '\n')
    print(report, flush=True)
    if not result['pass']:
        raise RuntimeError('static acceptance needs review')


def capture():
    if os.environ.get('CONDA_DEFAULT_ENV') != 'ascend':
        raise RuntimeError('activate ascend')
    folder = CASE / 'docs/evidence/8T/driver/c-stage' / time.strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    print(folder, flush=True)
    tty = DEVICE.resolve(strict=True)
    if subprocess.run(['fuser', str(tty)]).returncode != 1:
        raise RuntimeError('serial port occupied')
    env = dict(PATH='/usr/bin:/bin', HOME=os.environ['HOME'], LANG='C.UTF-8',
               PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
               ROS_DOMAIN_ID='87', ROS_LOCALHOST_ONLY='1', ROS_LOG_DIR=str(folder / 'ros'))
    shell = ['bash', '-ec', 'source /opt/ros/humble/setup.bash && exec "$@"', 'ros']
    args = [str(PREFIX / 'lib' / PACKAGE / 'r550_driver'), '--ros-args', '--params-file',
            str(PREFIX / 'share' / PACKAGE / 'config/aipro_8t_diff.yaml'),
            '-p', 'trace_samples:=true', '-p', 'pty_control:=false']
    with (folder / 'driver.log').open('w') as output:
        proc = subprocess.Popen(shell + args, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            base = Path('/proc') / str(proc.pid)
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError('driver failed, inspect driver.log')
                fds = [f for f in (base / 'fd').iterdir() if f.resolve() == tty]
                if fds:
                    break
                time.sleep(.05)
            if len(fds) != 1:
                raise RuntimeError('expected one chassis fd')
            info = (base / 'fdinfo' / fds[0].name).read_text()
            (folder / 'fdinfo.txt').write_text(str(tty) + '\n' + info)
            flags = int(re.search(r'flags:\s*(\d+)', info).group(1), 8)
            if flags & os.O_ACCMODE != os.O_RDONLY:
                raise RuntimeError('expected read-only descriptor')
            with (folder / 'topics.json').open('w') as out:
                subprocess.run(shell + ['/usr/bin/python3', '-B', __file__, '--ros'],
                               env=env, stdout=out, timeout=80, check=True)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if proc.returncode or subprocess.run(['fuser', str(tty)]).returncode != 1:
        raise RuntimeError('shutdown or release failed')
    summarize(folder)


if __name__ == '__main__':
    if sys.argv[1:] == ['--ros']:
        observe()
    elif not sys.argv[1:]:
        capture()
    else:
        raise SystemExit('unexpected arguments')
