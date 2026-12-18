"""Read R550 APP parameters on the 8T board. No gain setter or drive commands."""
import argparse
import json
import math
from pathlib import Path
import re
import statistics
import time


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


class Frames:
    def __init__(self):
        self.partial = b""
        self.items = []

    def feed(self, data):
        *frames, self.partial = (self.partial + data).split(b"$")
        self.items.extend((time.monotonic(), frame) for frame in frames)


def parameters(items):
    replies = [f for _, f in items if f.startswith(b"{C")]
    require(len(replies) == 1, "missing or multiple parameter replies")
    m = re.fullmatch(rb"\{C(\d+):(\d+):(\d+)(?::(\d+))?\}", replies[0])
    require(m, "invalid parameter reply")
    return tuple(int(v) if v is not None else None for v in m.groups())


def verify(items, imu, odom, volts, now):
    wheels, gyro = [], []
    for t, frame in items:
        a = re.fullmatch(rb"\{A(\d+):(\d+):(\d+):-?\d+\}", frame)
        b = re.fullmatch(rb"\{B(-?\d+):(-?\d+):(-?\d+)\}", frame)
        if a:
            wheels.append((t, tuple(map(int, a.groups()))))
        if b:
            gyro.append((t, tuple(map(int, b.groups()))))
    for stream, count, age in ((wheels, 20, .7), (gyro, 25, .7), (imu, 70, .5),
                               (odom, 70, .5), (volts, 5, 1.5)):
        require(len(stream) >= count and now - stream[-1][0] < age, "missing or stale data")
    require(all(v == (0., 0.) for _, v in odom), "ROS motion detected")
    require(all(v[:2] == (0, 0) for _, v in wheels), "BLE motion detected")
    percent = max(0, min(100, round((volts[-1][1] - 9.5) / 2.7 * 100)))
    require(abs(wheels[-1][1][2] - percent) <= 2, "battery mismatch")

    def matches(offset):
        return sum(any(abs(t - u - offset) < .13 and v == w for u, w in imu)
                   for t, v in gyro)

    hits = matches(0)
    baseline = max(matches(k) for k in (-1, -.5, .5, 1))
    print("gyro matches, shifted maximum, samples:", hits, baseline, len(gyro))
    require(hits >= 6 and hits > baseline + 2, "ambiguous ROS/BLE correlation")


def trace_data(items, imu, odom, volts, commands, start, end):
    """All timestamps are board monotonic receive times, in seconds."""
    wheels, gyro = [], []
    for t, frame in items:
        if t < start:
            continue
        a = re.fullmatch(rb"\{A(\d+):(\d+):(\d+):(-?\d+)\}", frame)
        b = re.fullmatch(rb"\{B(-?\d+):(-?\d+):(-?\d+)\}", frame)
        if a:
            wheels.append([t, *map(int, a.groups())])
        if b:
            gyro.append([t, *map(int, b.groups())])
    return dict(start=start, end=end, ble_cm_s_pct_gz=wheels, ble_gyro=gyro,
                imu_counts=[[t, *v] for t, v in imu if t >= start],
                odom=[[t, *v] for t, v in odom if t >= start],
                volts=[[t, v] for t, v in volts if t >= start],
                ros_commands=[row for row in commands if row[0] >= start])


def summarize(data):
    result = {}
    for key in ("ble_cm_s_pct_gz", "ble_gyro", "imu_counts", "odom", "volts"):
        rows = data[key]
        require(len(rows) >= 2, "incomplete stream " + key)
        gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
        result[key] = dict(n=len(rows), median_ms=round(statistics.median(gaps)*1000, 2),
                           max_ms=round(1000*max(gaps + [rows[0][0] - data["start"],
                                                        data["end"] - rows[-1][0]]), 2))
    result["wheel_peak_cm_s"] = [max(r[i] for r in data["ble_cm_s_pct_gz"]) for i in (1, 2)]
    result["odom_peak_abs"] = [max(abs(r[i]) for r in data["odom"]) for i in (1, 2)]
    result["imu_peak_rad_s"] = round(max(abs(r[3]) for r in data["imu_counts"])*.00026644, 5)
    result["volts_mean"] = round(statistics.mean(r[1] for r in data["volts"]), 3)
    result["ros_commands"] = len(data["ros_commands"])
    return result


def analyze_bench(data):
    """Analyze one bench action. Legacy trials stored yaw only, in mrad/s."""
    trial = data["trial"]
    require(trial["dry"] is False, "not a physical bench trial")
    writes, rows = trial["writes"], data["odom"]
    version = data.get("version", 1)
    require(version in (1, 2), "unknown trace version")
    for series, width in ((writes, version + 1), (rows, 3)):
        require(series and all(len(r) == width and all(math.isfinite(x) for x in r)
                               for r in series), "invalid sample")
        require(all(a[0] < b[0] for a, b in zip(series, series[1:])), "unordered samples")
    speeds = [tuple(r[1:]) if version == 2 else (0, r[1]) for r in writes]
    directions = {(0, 400): "left", (0, -400): "right", (32, 0): "forward", (-32, 0): "back"}
    directions[(0, 500)] = "left-extended"
    require((0, 0) in speeds and speeds[0] in directions, "missing motion or stop")
    k = speeds.index((0, 0))
    require(all(v == speeds[0] for v in speeds[:k]) and
            all(v == (0, 0) for v in speeds[k:]), "mixed commands")
    if version == 2:
        require(trial["direction"] == directions[speeds[0]], "wrong direction")
        require(len(writes)-k == 35 and not trial["errors"], "incomplete writes")
    start, zero = writes[0][0], writes[k][0]
    require(start <= trial["stop"] <= zero, "invalid stop timestamp")
    before = [r for r in rows if r[0] <= start]
    require(before and abs(before[-1][1]) <= .005 and abs(before[-1][2]) <= .02,
            "missing stationary baseline")
    samples = before[-1:] + [r for r in rows if r[0] > start]
    gap = max((b[0] - a[0] for a, b in zip(samples, samples[1:])), default=math.inf)
    require(gap <= .15 and samples[-1][0] >= zero + 2.5, "incomplete motion window")
    active = [t for t, v, w in samples if abs(v) > .005 or abs(w) > .02]
    require(active and samples[-1][0] - active[-1] >= .75, "missing onset or stationary tail")
    quiet = next(t for t, _, _ in samples if t >= zero and t > active[-1])
    onset = next((t for t, v, w in samples if abs(v) > .005 or abs(w) > .05), None)
    require(onset is not None, "no significant wheel response")
    peaks = {}
    wheel_events = {}
    for track in (.160, .177):
        peaks[str(track)] = [round(max(abs(v + s * track * w / 2)
                                      for _, v, w in samples), 6) for s in (-1, 1)]
    for side, sign in (("left", -1), ("right", 1)):
        # Inferred from odom, assuming a 160 mm track. No interpolation across samples.
        wheel = [(t, v + sign*.08*w) for t, v, w in samples if t >= start]
        moving = [(t, s) for t, s in wheel if abs(s) > .005]
        peak_t, peak = max(wheel, key=lambda pair: abs(pair[1]))
        ble = [r[0] for r in data.get("ble_cm_s_pct_gz", [])
               if r[0] >= start and r[1 if sign < 0 else 2] > 0]
        wheel_events[side] = dict(
            first_s=round(moving[0][0]-zero, 4) if moving else None,
            first_ble_s=round(ble[0]-zero, 4) if ble else None,
            signed_peak_m_s=round(peak, 6), peak_s=round(peak_t-zero, 4),
            last_above_threshold_s=round(moving[-1][0]-zero, 4) if moving else None,
            first_seen_after_zero=bool(moving and moving[0][0] > zero))
    return dict(direction=directions[speeds[0]], motion_writes=k, zero_writes=len(writes)-k,
                duration_s=round(zero-start, 4), onset_s=round(onset-start, 4),
                stop_write_ms=round((zero-trial["stop"])*1000, 3),
                quiet_after_zero_s=round(quiet-zero, 4), max_gap_s=round(gap, 4),
                estimated_abs_wheel_peaks_m_s=peaks, wheels_relative_to_zero=wheel_events)


def read(node, observe=None, seconds=12, on_ready=None, *, preflight_seconds=8):
    import dbus
    import dbus.mainloop.glib
    from gi.repository import GLib
    import rclpy
    from nav_msgs.msg import Odometry
    from geometry_msgs.msg import Twist
    from sensor_msgs.msg import Imu
    from std_msgs.msg import Float32
    from rclpy.qos import qos_profile_sensor_data as qos

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    dev, char = "org.bluez.Device1", "org.bluez.GattCharacteristic1"
    props = "org.freedesktop.DBus.Properties"

    def interface(path, kind):
        return dbus.Interface(bus.get_object("org.bluez", path), kind)

    objects = interface("/", "org.freedesktop.DBus.ObjectManager").GetManagedObjects
    targets = [p for p, v in objects().items() if v.get(dev, {}).get("Name") == "WHEELTEC-IOS"]
    require(len(targets) == 1, "expected one WHEELTEC-IOS in BlueZ")
    path = targets[0]
    device = interface(path, dev)
    properties = interface(path, props)
    frames, imu, odom, volts = Frames(), [], [], []
    commands = []
    ages = {}

    def on_imu(msg):
        ages["imu"] = time.time() - msg.header.stamp.sec - msg.header.stamp.nanosec * 1e-9
        v = msg.angular_velocity
        imu.append((time.monotonic(), tuple(round(a / .00026644) for a in (-v.y, v.x, v.z))))

    def on_odom(msg):
        ages["odom"] = time.time() - msg.header.stamp.sec - msg.header.stamp.nanosec * 1e-9
        v = msg.twist.twist
        odom.append((time.monotonic(), (v.linear.x, v.angular.z)))

    def notify(kind, changes, invalidated):
        if kind == char and "Value" in changes:
            frames.feed(bytes(changes["Value"]))

    def gather(seconds):
        end = time.monotonic() + seconds
        context = GLib.MainContext.default()
        while time.monotonic() < end:
            context.iteration(False)
            rclpy.spin_once(node, timeout_sec=.005)

    def idle():
        require(not any(node.count_publishers(t) for t in
                        ("/cmd_vel", "/static_check/unused_velocity")), "velocity publisher present")

    node.create_subscription(Imu, "/imu/data_raw", on_imu, qos)
    node.create_subscription(Odometry, "/odom", on_odom, qos)
    node.create_subscription(Float32, "/PowerVoltage",
                             lambda m: volts.append((time.monotonic(), m.data)), qos)
    if observe:
        for topic in ("/cmd_vel", "/static_check/unused_velocity"):
            node.create_subscription(Twist, topic, lambda m, topic=topic:
                                     commands.append([time.monotonic(), topic, m.linear.x, m.angular.z]), qos)
    gather(2)
    if not odom:
        gather(2)
    idle()
    require(odom and all(v == (0., 0.) for _, v in odom), "stationary odometry required")
    state = properties.GetAll(dev)
    require(not state["Connected"] and not state["Paired"], "device already in use or paired")
    device.Connect(timeout=10)
    try:
        for _ in range(40):
            if properties.Get(dev, "ServicesResolved"):
                break
            gather(.2)
        require(properties.Get(dev, "ServicesResolved"), "GATT service discovery timeout")
        chars = [p for p, v in objects().items() if p.startswith(path + "/")
                 and v.get(char, {}).get("UUID") == "0000ffe1-0000-1000-8000-00805f9b34fb"
                 and {"notify", "write"}.issubset(v[char]["Flags"])]
        require(len(chars) == 1, "expected one FFE1 characteristic")
        channel = interface(chars[0], char)
        bus.add_signal_receiver(notify, dbus_interface=props, signal_name="PropertiesChanged",
                                path=chars[0])
        channel.StartNotify()
        try:
            gather(preflight_seconds)
            if observe:
                idle()
                verify(frames.items, imu, odom, volts, time.monotonic())
                start = time.monotonic()
                if on_ready:
                    gather(.6)
                    idle()
                    verify(frames.items, imu, odom, volts, time.monotonic())
                    trial = on_ready(gather, idle, imu, odom, volts, frames.items, ages, commands)
                    data = trace_data(frames.items, imu, odom, volts, commands, start, time.monotonic())
                    return dict(data, version=2, trial=trial)
                print("Passive recording started", flush=True)
                gather(seconds)
                return trace_data(frames.items, imu, odom, volts, commands, start, time.monotonic())
            replies = []
            for _ in range(2):
                idle()
                verify(frames.items, imu, odom, volts, time.monotonic())
                require(sum(f.startswith(b"{C") for _, f in frames.items) == len(replies),
                        "unsolicited parameter reply")
                start = len(frames.items)
                channel.WriteValue(dbus.Array(b"{Q:P}", signature="y"),
                                   dbus.Dictionary({"type": "request"}, signature="sv"))
                gather(1.25)
                replies.append(parameters(frames.items[start:]))
            idle()
            verify(frames.items, imu, odom, volts, time.monotonic())
            require(replies[0] == replies[1], "parameter replies disagree")
            return replies[0]
        finally:
            channel.StopNotify()
    finally:
        if properties.Get(dev, "Connected"):
            device.Disconnect()
        require(not properties.Get(dev, "Connected"), "check BLE disconnect")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--observe", type=Path, help="save passive BLE/ROS trace, no APP query")
    modes.add_argument("--read", type=Path, help="offline summary, no devices or ROS required")
    parser.add_argument("--seconds", type=int, choices=range(5, 61), default=12)
    args = parser.parse_args()
    if args.read:
        data = json.loads(args.read.read_text(encoding="utf-8"))
        if data.get("error"):
            raise SystemExit(data["error"])
        if data.get("trial", {}).get("dry"):
            print(json.dumps(data["trial"]))
            raise SystemExit
        summary = summarize(data)
        if "trial" in data:
            try:
                summary["bench"] = analyze_bench(data)
            except RuntimeError as exc:
                summary["review_required"] = str(exc)
        print(json.dumps(summary))
        raise SystemExit(int("review_required" in summary))
    import rclpy
    if args.observe and (args.observe.exists() or not args.observe.parent.is_dir()):
        parser.error("choose a new report file under an existing directory")
    rclpy.init(args=[])
    node = rclpy.create_node("r550_pi_read")
    try:
        result = read(node, args.observe, args.seconds)
        if args.observe:
            with args.observe.open("x", encoding="utf-8") as output:
                json.dump(result, output, allow_nan=False)
            print(json.dumps(summarize(result)))
        else:
            rc, kp, ki, trim = result
            print(f"Two matching replies: RC_mm_s={rc} Kp={kp} Ki={ki} LineDiffParam={trim}")
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
