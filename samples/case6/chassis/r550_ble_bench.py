"""One supervised suspended forward test via WHEELTEC-IOS. No serial output."""
import argparse
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from diagnostics.r550_pi_read import read, require, summarize

CASE = Path(__file__).resolve().parents[1]
REPORTS = CASE / "docs/evidence/8T/bench"
STAGES = (.5, 2, 5, 15, 30, 60)
now = time.monotonic


def reader_only(pid):
    target = "/dev/ttyACM1"
    require(os.path.realpath("/dev/wheeltec_controller") == target, "unexpected controller")
    owners = subprocess.check_output(["fuser", target], stderr=subprocess.DEVNULL).split()
    require(owners == [str(pid).encode()], "serial ownership changed")
    root = Path("/proc") / str(pid)
    handles = [f.name for f in (root / "fd").iterdir() if os.path.realpath(f) == target]
    require(len(handles) == 1, "unexpected handles")
    flags = (root / "fdinfo" / handles[0]).read_text().split("flags:")[1].split()[0]
    require(int(flags, 8) & os.O_ACCMODE == os.O_RDONLY, "USB writer present")


def drive(send, pulse, duration):
    require(duration in STAGES, "invalid duration")
    try:
        send("Z")
        send("J")
        start = now()
        while now() - start < duration:
            if not pulse():
                return "guard"
            if now() - start >= duration:
                break
            send("A")
            time.sleep(min(.065, max(0, duration - (now() - start))))
        return "elapsed"
    finally:
        for _ in range(8):
            try:
                send("Z")
            except Exception as exc:
                print("STOP write failed", exc, file=sys.stderr, flush=True)
            time.sleep(.045)


def writer(path, duration):
    import dbus
    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)
    bus = dbus.SystemBus()
    channel = dbus.Interface(bus.get_object("org.bluez", path), "org.bluez.GattCharacteristic1")
    writes = []

    def send(code):
        t = now()
        channel.WriteValue(dbus.Array(code.encode(), signature="y"),
                           dbus.Dictionary({"type": "request"}, signature="sv"), timeout=.3)
        writes.append([t, code, now()])

    def pulse():
        if not select.select([0], [], [], .18)[0]:
            return False
        raw = os.read(0, 4096)
        if not raw or not raw.endswith(b"\n") or b"stop" in raw:
            return False
        return 0 <= now() - float(raw.splitlines()[-1]) < .12

    reason = "error"
    try:
        reason = drive(send, pulse, duration)
    except Exception as exc:
        reason = repr(exc)
    print(json.dumps(dict(writes=writes, reason=reason)), flush=True)


def guard(imu, odom, volts, items, ages, commands, *, direction="forward"):
    t = now()
    require(not commands, "unexpected ROS commands")
    require(len(ages) == 2 and all(-.05 <= a <= .15 for a in ages.values())
            and t - min(imu[-1][0], odom[-1][0]) < .15, "stale ROS")
    require(t-volts[-1][0] < 1.5 and 10.8 < volts[-1][1] < 12.7, "voltage")
    require(all(abs(v[2])*.00026644 < .07 for _, v in imu[-4:]), "body motion")
    for _, (v, w) in odom[-4:]:
        if direction in ("forward", "reverse"):
            speed = v if direction == "forward" else -v
            require(-.03 <= speed <= .65 and abs(w) <= 1.5, "unexpected speed or wheel mismatch")
        else:
            require(direction in ("left", "right"), "unknown direction")
            yaw = w if direction == "left" else -w
            require(abs(v) <= .10 and -.10 <= yaw <= 1.5, "unexpected turn feedback")
    rows = [(s, f) for s, f in items[-12:] if re.fullmatch(rb"{A\d+:\d+:\d+:-?\d+}", f)]
    require(rows and t-rows[-1][0] <= .55, "stale BLE")
    wheels = list(map(int, rows[-1][1][2:].split(b":")[:2]))
    require(max(wheels) <= 65, "wheel speed")
    return min(wheels)


def capture(duration, reader, gather, idle, imu, odom, volts, items, ages, commands):
    import dbus
    objects = dbus.Interface(dbus.SystemBus().get_object("org.bluez", "/"),
                             "org.freedesktop.DBus.ObjectManager").GetManagedObjects()
    paths = [str(p) for p, obj in objects.items()
             if obj.get("org.bluez.GattCharacteristic1", {}).get("Notifying")
             and obj["org.bluez.GattCharacteristic1"]["UUID"] == "0000ffe1-0000-1000-8000-00805f9b34fb"
             and objects.get(str(p).split("/service")[0], {}).get("org.bluez.Device1", {}).get("Name")
             == "WHEELTEC-IOS"]
    require(len(paths) == 1, "no unique verified channel")
    reader_only(reader)
    gather(.1)
    idle()
    guard(imu, odom, volts, items, ages, commands)
    proc = subprocess.Popen([sys.executable, "-Bu", "-c",
        "from chassis.r550_ble_bench import writer; import sys; writer(sys.argv[1],float(sys.argv[2]))",
        paths[0], str(duration)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
    fault = None
    start = last = now()
    try:
        while proc.poll() is None and now()-start < duration + 1.:
            gather(.025)
            idle()
            if guard(imu, odom, volts, items, ages, commands):
                last = now()
            if now()-last > 1.2:
                raise RuntimeError("paired response absent")
            os.write(proc.stdin.fileno(), f"{now()}\n".encode())
    except BrokenPipeError:
        pass
    except BaseException as exc:
        fault = repr(exc)
    finally:
        proc.stdin.close()
    raw = proc.stdout.readline()
    proc.wait(timeout=5)
    result = json.loads(raw)
    result.update(duration=duration, guard=fault)
    gather(12.3)
    return result


def worker(duration, reader):
    import rclpy
    from functools import partial
    rclpy.init(args=[])
    node = rclpy.create_node("r550_ble_suspended")
    try:
        data = read(node, observe=True, on_ready=partial(capture, duration, reader))
        data["ble_control"] = data.pop("trial")
        print(json.dumps(data, allow_nan=False), flush=True)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suspended-forward", type=float, required=True, choices=STAGES)
    parser.add_argument("--reader-pid", type=int, required=True)
    args = parser.parse_args()
    require(CASE == Path("/home/HwHiAiUser/Ascend310B/samples/case6") and
            REPORTS.resolve(strict=True) == REPORTS and os.getenv("CONDA_DEFAULT_ENV") == "ascend",
            "board only")
    reader_only(args.reader_pid)
    path = REPORTS / f"ble-forward-{time.time_ns()}.json"
    print(path.name, flush=True)
    env = dict(HOME=os.environ["HOME"], PATH="/usr/bin:/bin", ROS_DOMAIN_ID="46",
               ROS_LOCALHOST_ONLY="1", ROS_LOG_DIR=str(REPORTS), PYTHONNOUSERSITE="1",
               OPENBLAS_NUM_THREADS="1")
    with path.open("x") as out:
        raw = subprocess.check_output(["bash", "-ec",
            "source /opt/ros/humble/setup.bash && exec /usr/bin/python3 -Bu -c "
            "'from chassis.r550_ble_bench import worker; import sys; worker(float(sys.argv[1]),int(sys.argv[2]))' "
            '"$1" "$2"', "ros", str(args.suspended_forward), str(args.reader_pid)], env=env)
        data = json.loads(raw.splitlines()[-1])
        json.dump(data, out, allow_nan=False)
    c = data["ble_control"]
    moves = [t for t, code, _ in c["writes"] if code == "A"]
    stops = [t for t, code, _ in c["writes"] if code == "Z" and moves and t > moves[-1]]
    print(c["reason"], c["guard"], "A", len(moves), "Z after A", len(stops), flush=True)
    require(moves and stops, "check drive immediately")
    print("elapsed", stops[0]-moves[0], summarize(data))
    wheels = data["ble_cm_s_pct_gz"]
    print("moving", [(round(t-stops[0], 3), l, r) for t,l,r,*_ in wheels if l or r][-16:])
    require(c["reason"] == "elapsed" and not c["guard"] and len(stops) == 8 and
            any(l and r for t,l,r,*_ in wheels) and all(not (r[1] or r[2]) for r in wheels[-12:]),
            "review required")


if __name__ == "__main__":
    main()
