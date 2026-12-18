"""One suspended trial through the stock ROS 2 driver. No device writes."""
import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

from chassis.r550_ble_bench import CASE, REPORTS, STAGES, guard
from diagnostics.r550_pi_read import read, require, summarize

now = time.monotonic
AXES = {"forward": (1, 0), "reverse": (-1, 0), "left": (0, 1), "right": (0, -1)}


def driver_topic(pid, custom=False):
    target = "/dev/ttyACM1"
    require(os.path.realpath("/dev/wheeltec_controller") == target, "controller changed")
    owners = subprocess.check_output(["fuser", target], stderr=subprocess.DEVNULL).split()
    require(owners == [str(pid).encode()], "driver must be sole serial owner")
    root = Path("/proc") / str(pid)
    expected = "r550_driver" if custom else "wheeltec_robot_node"
    require((root / "exe").resolve().name == expected, "wrong driver")
    args = (root / "cmdline").read_bytes().decode().split("\0")
    remaps = [s.split(":=")[1] for s in args if s.startswith("/cmd_vel:=/case6_bench/")]
    mode = "suspended_control:=true" if custom else "car_mode:=mini_diff"
    require(len(remaps) == 1 and mode in args, "wrong ROS configuration")
    return remaps[0]


def run_stage(send, heartbeat, duration, latency=False):
    require(duration in STAGES and (not latency or duration==5), "invalid stage")
    try:
        start = None
        while start is None or now() - start < duration:
            if not heartbeat():
                return "guard"
            if start is None:
                start = now()
            if now() - start >= duration:
                break
            send(.4 if latency and latency!='custom50' else .5)
            time.sleep(min(.1, max(0., duration - (now() - start))))
        return "elapsed"
    finally:
        for _ in range(20):
            try:
                send(0.)
            except Exception as exc:
                print("zero publish failed", exc, file=sys.stderr, flush=True)
            time.sleep(.05)


def publisher(topic, duration, direction, latency=''):
    require(not latency or (duration==5 and ((direction=='left' and latency in ('custom','custom50','stock'))
            or (direction=='right' and latency=='custom'))),
            'latency trial only')
    import rclpy
    from geometry_msgs.msg import Twist
    from rclpy.signals import SignalHandlerOptions
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("r550_suspended_" + direction)
    x, z = AXES[direction]
    pub = node.create_publisher(Twist, topic, 1)
    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)

    def heartbeat():
        if not select.select([0], [], [], .16)[0]:
            return False
        raw = os.read(0, 4096)
        return bool(raw and raw.endswith(b"\n") and 0 <= now()-float(raw.splitlines()[-1]) < .12
                    and pub.get_subscription_count() == 1 and node.count_publishers(topic) == 1)

    sent = []

    def send(v):
        msg = Twist()
        msg.linear.x = x * v
        msg.angular.z = z * v
        pub.publish(msg)
        sent.append([now(), msg.linear.x, msg.angular.z])

    def arm(value):
        from std_srvs.srv import SetBool
        client = node.create_client(SetBool,'/ascend_r550_driver/enable')
        require(client.wait_for_service(timeout_sec=2.),'enable unavailable')
        future = client.call_async(SetBool.Request(data=value))
        rclpy.spin_until_future_complete(node,future,timeout_sec=1.)
        require(future.done() and future.result().success,'enable/disable failed')

    try:
        deadline = now()+4
        while not pub.get_subscription_count() and now() < deadline:
            rclpy.spin_once(node, timeout_sec=.04)
        require(pub.get_subscription_count() == 1, "missing or extra subscriber")
        if latency in ('custom','custom50'):
            arm(True)
        for _ in range(5):
            send(0.)
            time.sleep(.05)
        print("READY", flush=True)
        reason = run_stage(send, heartbeat, duration, latency)
        if latency in ('custom','custom50'):
            arm(False)
        print(json.dumps(dict(reason=reason, sent=sent)), flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()


def capture(node, pid, duration, direction, gather, idle, imu, odom, volts, items, ages, commands, latency=''):
    custom = latency in ('custom','custom50')
    topic = driver_topic(pid,custom)
    name = 'ascend_r550_driver' if custom else 'wheeltec_robot'
    subs = node.get_subscriptions_info_by_topic(topic)
    require([s.node_name for s in subs] == [name] and
            not node.count_publishers(topic), "unexpected ROS endpoints")
    if latency:
        for path in ('/odom','/imu/data_raw','/PowerVoltage'):
            require([s.node_name for s in node.get_publishers_info_by_topic(path)]==[name],
                    'unexpected feedback source')
        gather(.8)
        require(len(odom)>=40 and all(v==(0.,0.) for _,v in odom[-40:]),'not stationary')
    proc = subprocess.Popen([sys.executable, "-Bu", "-c",
        "from chassis.r550_ros_bench import publisher; import sys; publisher(sys.argv[1],float(sys.argv[2]),*sys.argv[3:])",
        topic, str(duration), direction,latency], stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
    fault = None
    start = now()
    first = last = None
    try:
        while not select.select([proc.stdout], [], [], 0)[0]:
            require(now()-start < 9, "publisher startup timeout")
            gather(.02)
        require(proc.stdout.readline().strip() == b"READY", "publisher startup failed")
        start = now()
        while now()-start < duration + .1 and proc.poll() is None:
            gather(.025)
            if first is not None and now()-first>=duration:
                break
            idle()
            moving = guard(imu, odom, volts, items, ages, commands, direction=direction)
            if first is None:
                require(not moving and odom[-1][1] == (0., 0.), "not stationary")
                first = now()
            if moving:
                last = now()
            if last is None and direction in ("left", "right"):
                require(now()-first < 3.2, "no paired turn onset")
            else:
                require(now()-(last or first) < 1.2, "paired wheel feedback absent")
            os.write(proc.stdin.fileno(), f"{now()}\n".encode())
    except (Exception, KeyboardInterrupt) as exc:
        fault = repr(exc)
    finally:
        proc.stdin.close()
    gather(14.)
    result = json.loads(proc.stdout.readline())
    require(proc.wait(timeout=3) == 0, "publisher failed")
    return dict(topic=topic, pid=pid, direction=direction, stage=duration, guard=fault, first_pulse=first, **result)


def worker(pid, duration, direction):
    import rclpy
    rclpy.init(args=[])
    node = rclpy.create_node("r550_stock_monitor")
    try:
        data = read(node, observe=True, preflight_seconds=18,
                    on_ready=partial(capture, node, pid, duration, direction))
        data["version"] = 3
        data["ros_control"] = data.pop("trial")
        print(json.dumps(data, allow_nan=False), flush=True)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for direction in AXES:
        modes.add_argument("--suspended-" + direction, type=float, choices=STAGES)
    parser.add_argument("--driver-pid", type=int, required=True)
    args = parser.parse_args()
    direction = next(d for d in AXES if getattr(args, "suspended_" + d))
    duration = getattr(args, "suspended_" + direction)
    require(CASE == Path("/home/HwHiAiUser/Ascend310B/samples/case6") and
            REPORTS.resolve(strict=True) == REPORTS and os.getenv("CONDA_DEFAULT_ENV") == "ascend",
            "board only")
    driver_topic(args.driver_pid)
    digest = hashlib.sha256(Path(f"/proc/{args.driver_pid}/exe").read_bytes()).hexdigest()
    path = REPORTS / f"stock-{direction}-{time.time_ns()}.json"
    print(path.name, flush=True)
    env = dict(HOME=os.environ["HOME"], PATH="/usr/bin:/bin", ROS_DOMAIN_ID="46",
               ROS_LOCALHOST_ONLY="1", ROS_LOG_DIR=str(REPORTS), PYTHONNOUSERSITE="1",
               OPENBLAS_NUM_THREADS="1")
    with path.open("x") as out:
        raw = subprocess.check_output(["bash", "-ec",
            "source /opt/ros/humble/setup.bash && exec /usr/bin/python3 -Bu -c "
            "'from chassis.r550_ros_bench import worker; import sys; worker(int(sys.argv[1]),float(sys.argv[2]),sys.argv[3])' "
            '"$1" "$2" "$3"', "ros", str(args.driver_pid), str(duration), direction], env=env)
        data = json.loads(raw.splitlines()[-1])
        data["driver_sha256"] = digest
        json.dump(data, out, allow_nan=False)
    c = data["ros_control"]
    sent = c["sent"]
    moving = [t for t, v, w in sent if v or w]
    stops = [t for t, v, w in sent if not (v or w) and moving and t > moving[-1]]
    print(c["reason"], c["guard"], len(moving), len(stops), summarize(data))
    require(c["reason"] == "elapsed" and not c["guard"] and moving and len(stops) == 20,
            "review required")
    print("duration", stops[0]-moving[0])


if __name__ == "__main__":
    main()
