"""Suspended profile or a single, matched 5 s turn latency trial."""
import argparse
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

from chassis.r550_ble_bench import CASE, guard
from chassis.r550_ros_bench import AXES
from diagnostics.r550_pi_read import read, require, trace_data

now = time.monotonic
ROOT = CASE / 'docs/evidence/8T/driver/d-stage'
PREFIX = CASE / 'ros2/install/ascend_r550_driver'
EXE = PREFIX / 'lib/ascend_r550_driver/r550_driver'
PORT = '/dev/wheeltec_controller'
STOCK = CASE/'ros2_ws/install/turn_on_wheeltec_robot/lib/turn_on_wheeltec_robot/wheeltec_robot_node'


def failed(reason):
    return dict(ok=False,other_checks=False,tail_review=True,failure=reason)


def serial_timing(lines, result):
    """Compare successful host writes with the two ROS publish timestamps."""
    tx = [(int(t)*1e-9,int(v),int(w)) for tag,t,v,w in
          (line.split() for line in lines if line.startswith('tx '))]
    moving = [t for t,v,w in tx if v or w]
    if not moving:
        return dict(ok=False,failure='no serial motion')
    zero = next((t for t,v,w in tx if t>moving[0] and not (v or w)),None)
    if zero is None:
        return dict(ok=False,failure='no serial stop')
    start_delay = moving[0]-result['first_publish']
    stop_delay = zero-result['zero_publish']
    target = round(result.get('target',.4)*1000)
    return dict(ok=(target in (-400,400,500) and moving[-1]<zero and all(v==0 and w in (0,target & 0xffff) for t,v,w in tx)
                    and -.01<=start_delay<.15 and -.01<=stop_delay<.15),
                count=len(moving),first_write_delay=start_delay,zero_write_delay=stop_delay,
                resumed=moving[-1]>zero)


def latency_report(data):
    target = data.get('target',.4)
    sent = data['sent']
    moving = [t for t,v,w in sent if v or w]
    if not moving:
        return failed('no motion command')
    start = moving[0]
    zeros = [t for t,v,w in sent if t>start and not (v or w)]
    if not zeros:
        return failed('no stop command')
    stop = zeros[0]
    direction = data.get('direction','left')
    if direction not in ('left','right') or (direction=='right' and target!=-.4) or (
            direction=='left' and target not in (.4,.5)):
        return failed('unexpected target or direction')
    result = analyze(data,start,stop,direction)
    result.update(first_publish=start,zero_publish=stop,commands=len(moving),target=target,
                  guard=data.get('guard'),reason=data.get('reason'))
    for key,index in [('left_onset',1),('right_onset',2)]:
        result[key] = next((r[0]-start for r in data['ble_cm_s_pct_gz']
                            if r[0]>=start and r[index]),None)
    result['odom_onset'] = next((t-start for t,v,w in data['odom'] if t>=start and abs(w)>.05),None)
    result['publish_ok'] = (not data.get('guard') and data.get('reason')=='elapsed'
        and len(zeros)==20 and moving[-1]<stop and abs(stop-start-5)<.15
        and all(v==0 and w in (0.,target) for t,v,w in sent)
        and max(b-a for a,b in zip(moving,moving[1:]+[stop]))<.2)
    imu = data.get('imu_counts',[])
    result['imu_ok'] = bool(imu and imu[-1][0]>=stop+12 and
        all(abs(row[-1]*.00026644)<.07 for row in imu) and
        all(0<=b[0]-a[0]<.15 for a,b in zip(imu,imu[1:])))
    result['ok'] = (result['ok'] and result['publish_ok'] and result['imu_ok']
                    and result['odom_onset'] is not None and result['odom_onset']<3.2)
    return result


def analyze(data, start, stop, direction):
    x, z = AXES[direction]
    wheels = data['ble_cm_s_pct_gz']
    odom = data['odom']
    onset = next((t for t, l, r, *_ in wheels if start <= t < stop and l and r),None)
    zero = next((t for t, l, r, *_ in wheels if t >= stop and not (l or r)),None)
    if onset is None or zero is None:
        return failed('no paired onset' if onset is None else 'no paired stop')
    steady = start + min(3., (stop-start)*.75)
    active = [(l, r) for t, l, r, *_ in wheels if onset <= t < stop]
    speeds = [(v, w) for t, v, w in odom if steady <= t < stop]
    stable = [(l, r) for t, l, r, *_ in wheels if steady <= t < stop]
    if not speeds or not stable or not data['volts']:
        return failed('missing steady samples')
    avg = statistics.mean(x*v + z*w for v, w in speeds)
    correct = sum((v-.08*w)*(x-z) > 0 and (v+.08*w)*(x+z) > 0 for v, w in speeds)
    tail = [(t, v, w) for t, v, w in odom if t > stop and (v or w)]
    significant = [t for t, v, w in tail if max(abs(v-.08*w), abs(v+.08*w)) > .005]
    gaps = [b[0]-a[0] for a, b in zip(odom, odom[1:]) if a[0] >= start]
    ble_gaps = [b[0]-a[0] for a, b in zip(wheels, wheels[1:]) if a[0] >= start]
    if not gaps or not ble_gaps:
        return failed('insufficient feedback')
    result = dict(seconds=stop-start, onset=onset-start, zero=zero-stop,
                  last_odom=(tail[-1][0]-stop if tail else None),
                  last_wheel=(significant[-1]-stop if significant else None),
                  steady=avg*(x+z), left=statistics.mean(a for a, b in stable),
                  right=statistics.mean(b for a, b in stable), paired=len(active),
                  dropouts=sum(not (a and b) for a, b in active),
                  reactivation=sum(bool(l or r) for t, l, r, *_ in wheels if t > zero),
                  sign_ok=correct, count=len(speeds), max_gap=max(gaps),
                  max_ble_gap=max(ble_gaps), voltage=min(v for _, v in data['volts']),
                  peak=max(x*v + z*w for t, v, w in odom if t >= start))
    result['tail_review'] = bool(significant and significant[-1]-stop >= 2)
    result['late_motion'] = any(t>=stop+2 and (abs(v)>.01 or abs(w)>.05)
                                for t,v,w in tail)
    result['other_checks'] = (result['dropouts'] == result['reactivation'] == 0 and
                    correct == len(speeds) and (stop-start < 10 or abs(avg-.5) <= .025)
                    and not result['late_motion'] and onset-start <= (1.2 if x else 3.2)
                    and zero-stop < 2 and all(10.8<v<12.7 for _,v in data['volts'])
                    and wheels[-1][0]-stop >= 12 and odom[-1][0]-stop >= 12
                    and (not tail or odom[-1][0]-tail[-1][0] >= .75) and max(gaps) < .15
                    and max(ble_gaps) < .55 and not data['ros_commands'])
    result['ok'] = result['other_checks'] and not result['tail_review']
    return result


def monitor(folder, direction, topic, pid, reviewed, latency=''):
    import rclpy
    from geometry_msgs.msg import Twist
    from std_srvs.srv import SetBool
    rclpy.init(args=[])
    node = rclpy.create_node('r550_suspended_monitor')
    enable = node.create_client(SetBool, '/ascend_r550_driver/enable')
    pub = node.create_publisher(Twist, topic, 1)
    x, z = AXES[direction]
    if latency:
        node.destroy_publisher(pub)

    def stages(gather, idle, imu, odom, volts, items, ages, commands):
        if latency:
            from chassis.r550_ros_bench import capture
            require(Path(f'/proc/{pid}/exe').resolve()==(STOCK if latency=='stock' else EXE),
                    'wrong binary')
            begin = now()
            trial = capture(node,pid,5,direction,gather,idle,imu,odom,volts,items,ages,commands,latency)
            data = trace_data(items,imu,odom,volts,commands,begin,now())
            data.update(trial)
            data['target'] = AXES[direction][1]*(.5 if latency=='custom50' else .4)
            (folder/'latency.json').write_text(json.dumps(data,allow_nan=False))
            result = latency_report(data)
            (folder/'summary.json').write_text(json.dumps(result,allow_nan=False))
            print(json.dumps(result),flush=True)
            require(result['ok'],'review response')
            return True

        def check():
            idle()
            require(pub.get_subscription_count() == node.count_publishers(topic) == 1,
                    'control endpoints changed')
            return guard(imu, odom, volts, items, ages, commands, direction=direction)

        def switch(value):
            future = enable.call_async(SetBool.Request(data=value))
            deadline = now()+1
            while not future.done() and now() < deadline:
                gather(.01)
            require(future.done() and future.result().success, 'enable/disable rejected')

        stages_to_run = (60,) if reviewed else (2 if x else 5, 60)
        for duration in stages_to_run:
            owners = subprocess.check_output(['fuser', PORT], stderr=subprocess.DEVNULL).split()
            require(owners == [str(pid).encode()] and Path(f'/proc/{pid}/exe').resolve() == EXE,
                    'driver ownership mismatch')
            for name in (topic, '/odom', '/imu/data_raw', '/PowerVoltage'):
                endpoints = (node.get_subscriptions_info_by_topic if name == topic
                             else node.get_publishers_info_by_topic)(name)
                require([p.node_name for p in endpoints] == ['ascend_r550_driver'], 'endpoints')
            # Endpoint inspection and BLE correlation do not spin the ROS executor.
            gather(.8)
            print('preflight ages', ages, now()-odom[-1][0], flush=True)
            require(not check() and all(v == (0., 0.) for _, v in odom[-40:]), 'not stationary')
            require(abs(statistics.mean(v[2] for _, v in imu[-40:])*.00026644) < .01, 'gyro')
            begin = now()
            sent = []
            fault = None
            start = stop = last = None

            def send(speed):
                m = Twist()
                m.linear.x, m.angular.z = x*speed, z*speed
                pub.publish(m)
                sent.append([now(), m.linear.x, m.angular.z])

            print('starting', direction, duration, flush=True)
            try:
                switch(True)
                for _ in range(3):
                    send(0.)
                    gather(.045)
                require(not check(), 'moving before command')
                start = now()
                next_cmd = start
                while now()-start < duration:
                    if check():
                        last = now()
                    require(now()-(last or start) < (1.2 if x or last else 3.2), 'paired response')
                    if now() >= next_cmd:
                        send(.5)
                        next_cmd = now()+.1
                    gather(min(.02, max(0., start+duration-now())))
            except (Exception, KeyboardInterrupt) as exc:
                fault = repr(exc)
            finally:
                stop = now()
                send(0.)
                try:
                    switch(False)
                except Exception as exc:
                    fault = fault or repr(exc)
                for _ in range(19):
                    send(0.)
                    gather(.05)
            print('zero requested', direction, duration, fault, flush=True)
            gather(12.6)
            data = trace_data(items, imu, odom, volts, commands, begin, now())
            data.update(direction=direction, sent=sent, fault=fault, start_cmd=start, stop_cmd=stop)
            path = folder / f'{duration}s.json'
            path.write_text(json.dumps(data, allow_nan=False))
            require(not fault and start and abs(stop-start-duration) < .15, str(fault))
            result = analyze(data, start, stop, direction)
            print(json.dumps(result), flush=True)
            (folder / f'{duration}s-summary.json').write_text(json.dumps(result))
            require(result['ok'], 'review wheel/odometry traces before proceeding')
        return True

    try:
        read(node, observe=True, preflight_seconds=18, on_ready=stages)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def run(direction, reviewed, latency=''):
    require(not latency or (not reviewed and ((latency in ('stock','custom','custom50') and direction=='left')
            or (latency=='custom' and direction=='right'))),'invalid latency direction')
    require(CASE == Path('/home/HwHiAiUser/Ascend310B/samples/case6') and
            os.getenv('CONDA_DEFAULT_ENV') == 'ascend' and ROOT.resolve(strict=True) == ROOT,
            'dedicated board only')
    require(subprocess.run(['fuser', PORT]).returncode == 1, 'chassis occupied')
    if reviewed:
        previous = ROOT / reviewed
        require(previous.resolve().parent == ROOT and previous.name.endswith('-'+direction)
                and not (previous / '60s.json').exists(), 'invalid short trial')
        data = json.loads((previous / ('2s.json' if direction in ('forward', 'reverse')
                                      else '5s.json')).read_text())
        result = analyze(data, data['start_cmd'], data['stop_cmd'], direction)
        require(not data['fault'] and data['direction'] == direction and
                result['other_checks'], 'short trial failed')
        if result['tail_review']:
            # Only allow explicit operator review of isolated sub-centimetre/s samples.
            end = data['stop_cmd']
            late = [(t, abs(v)+.08*abs(w)) for t, v, w in data['odom']
                    if t-end >= 2 and abs(v)+.08*abs(w) > .005]
            require(len(late) <= 2 and all(speed < .01 for _, speed in late) and
                    all(b[0]-a[0] > 1 for a, b in zip(late, late[1:])) and
                    data['odom'][-1][0]-late[-1][0] >= 4, 'unresolved tail')
            print('operator-reviewed late samples', late, flush=True)
    folder = ROOT / (time.strftime('%Y%m%d-%H%M%S-') + (latency+'-' if latency else '') + direction)
    folder.mkdir()
    if reviewed:
        (folder / 'reviewed-short.txt').write_text(reviewed + '\n')
    print(folder, flush=True)
    env = dict(HOME=os.environ['HOME'], PATH='/usr/bin:/bin', ROS_DOMAIN_ID='87',
               ROS_LOCALHOST_ONLY='1', ROS_LOG_DIR=str(folder / 'ros'), PYTHONNOUSERSITE='1',
               PYTHONDONTWRITEBYTECODE='1', OPENBLAS_NUM_THREADS='1')
    shell = ['bash', '-ec', 'source /opt/ros/humble/setup.bash && exec "$@"', 'ros']
    topic = f'/case6_bench/suspended_{os.getpid()}'
    with (folder / 'driver.log').open('x') as log:
        args = [str(EXE), '--ros-args', '-p', 'port:='+PORT,'-p', 'suspended_control:=true']
        if latency=='stock':
            require(Path(PORT).resolve()==Path('/dev/ttyACM1') and
                    Path('/sys/class/tty/ttyACM1/device/../serial').read_text().strip()=='0002',
                    'wrong stock controller')
            shell = ['bash','-ec','source "$1"; shift; exec "$@"','ros',str(CASE/'ros2_ws/install/setup.bash')]
            args = [str(STOCK),'--ros-args','-p','usart_port_name:='+PORT,'-p','car_mode:=mini_diff']
        driver = subprocess.Popen(shell + args + ['-r', '/cmd_vel:='+topic],
            env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            subprocess.run(shell + ['/usr/bin/python3', '-Bu', '-c',
                'from chassis.r550_driver_bench import monitor; from pathlib import Path; '
                'import sys; monitor(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6])',
                str(folder), direction, topic, str(driver.pid), reviewed, latency], env=env, timeout=155, check=True)
        finally:
            if driver.poll() is None:
                driver.send_signal(signal.SIGINT)
            require(driver.wait(timeout=5) == 0, 'driver exit failed')
    require(subprocess.run(['fuser', PORT]).returncode == 1, 'serial not released')
    if latency in ('custom','custom50'):
        summary = json.loads((folder/'summary.json').read_text())
        tx = serial_timing((folder/'driver.log').read_text().splitlines(),summary)
        (folder/'serial.json').write_text(json.dumps(tx,allow_nan=False))
        require(tx['ok'],'review serial timing')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--suspended', required=True, choices=AXES)
    parser.add_argument('--reviewed-short', default='')
    parser.add_argument('--latency',choices=('stock','custom','custom50'),default='')
    args = parser.parse_args()
    run(args.suspended, args.reviewed_short, args.latency)
