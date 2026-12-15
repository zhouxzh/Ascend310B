"""R550 单次运动记录与复盘。只读话题，不发布速度，不打开串口。"""
import argparse
import json
import math
import sys
import time
from pathlib import Path


class Trace:
    """用同一进程的单调时钟记录一次动作，停稳后再写文件。"""

    def __init__(self, source):
        self.data = {"source": source, "events": []}
        self.start = time.monotonic()

    def add(self, kind, *values):
        self.data["events"].append([time.monotonic() - self.start, kind, *values])

    def save(self, path):
        with Path(path).open("x", encoding="utf-8") as stream:
            json.dump(self.data, stream, ensure_ascii=False, allow_nan=False)


def analyze(data):
    """返回单段运动量。时间为接收时间，角度来自里程计，非独立真值。"""
    if not isinstance(data, dict) or data.get("source") not in ("ros", "serial", "demo"):
        raise ValueError("缺少有效的记录来源")
    events = data.get("events")
    if not isinstance(events, list):
        raise ValueError("缺少事件列表")
    odom, commands = [], []
    last = -1
    reason = None
    for row in events:
        if not isinstance(row, list) or len(row) < 3:
            raise ValueError("事件格式错误")
        t, kind, *values = row
        if type(t) not in (int, float) or not math.isfinite(t) or t < 0 or t < last:
            raise ValueError("事件时间必须非负且递增")
        last = t
        if kind == "reason" and len(values) == 1 and isinstance(values[0], str):
            if reason is None and commands and any(commands[-1][1:]):
                reason = values[0]
            continue
        size = {"cmd": 2, "odom": 5}.get(kind)
        if len(values) != size or not all(type(v) in (float, int) and math.isfinite(v) for v in values):
            raise ValueError("事件类型、数值或字段数量错误")
        if kind == "cmd":
            if commands or any(values):
                commands.append((t, *values))
        else:
            odom.append((t, *values))
    if not commands:
        raise ValueError("没有非零指令。检查指令来源与话题重映射")
    start, v, w = commands[0]
    if v and w:
        raise ValueError("仅分析直行、倒车或原地转向")
    stop = None
    for t, vx, wz in commands:
        if not (vx or wz):
            if stop is None:
                stop = t
        elif stop is not None or vx * v + wz * w <= 0 or (vx and wz):
            raise ValueError("含多个动作或变向，请按单次动作拆分")
    if stop is None:
        raise ValueError("缺少零速事件，不能估算停车后运动量")
    before = [o for o in odom if o[0] <= start]
    if not before or start - before[-1][0] > .15:
        raise ValueError("缺少起步前的新鲜里程计")
    origin = before[-1]
    _, x, y, yaw, v0, w0 = origin
    if abs(v0) > .005 or abs(w0) > .02:
        raise ValueError("起点未静止")
    samples = [origin] + [o for o in odom if o[0] > start]
    if len(samples) < 2 or samples[-1][0] < stop + 2.5:
        raise ValueError("零速后需至少 2.5 秒连续反馈")
    gap = max(b[0] - a[0] for a, b in zip(samples, samples[1:]))
    if gap > .15:
        raise ValueError(f"里程计接收间隔达到 {gap:.3f} s，无法可靠复盘")
    angle = 0.
    previous = yaw
    first = quiet = None
    at_stop = 0.
    for t, px, py, heading, speed, rate in samples:
        angle += math.remainder(heading - previous, math.tau)
        previous = heading
        forward = (px - x) * math.cos(yaw) + (py - y) * math.sin(yaw)
        value = math.degrees(angle) if w else forward * 100
        if first is None and abs(value) >= (1 if w else .3):
            first = t
        if t <= stop:
            at_stop = value
        if t < stop or abs(speed) > .005 or abs(rate) > .02:
            quiet = None
        elif quiet is None:
            quiet = t
    if quiet is None or samples[-1][0] - quiet < .75:
        raise ValueError("末尾未观察到连续 0.75 秒静止反馈")
    unit = "度" if w else "cm"
    return {
        "记录来源": data["source"],
        "动作": ("左转" if w > 0 else "右转") if w else ("前进" if v > 0 else "倒车"),
        "首个停车原因": reason or "未记录，不能从零速推断",
        "指令至起步判据_s": None if first is None else round(first - start, 3),
        "指令至零速_s": round(stop - start, 3),
        "零速至末段静止开始_s": round(quiet - stop, 3),
        f"零速前最后采样_{unit}": round(at_stop, 3),
        f"停稳累计_{unit}": round(value, 3),
        f"零速后变化估计_{unit}": round(value - at_stop, 3),
        "峰值线速度_m_s": round(max(abs(o[4]) for o in samples), 4),
        "峰值角速度_rad_s": round(max(abs(o[5]) for o in samples), 4),
        "最大里程计接收间隔_s": round(gap, 4),
    }


def observe(path, topic):
    import rclpy
    from rclpy.executors import ExternalShutdownException
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data

    if path.exists() or not path.parent.is_dir():
        raise ValueError("请使用已有报告目录中的新文件名")
    rclpy.init()
    node = rclpy.create_node("r550_trace_observer")
    trace = Trace("ros")

    def on_odom(msg):
        p, twist = msg.pose.pose, msg.twist.twist
        q = p.orientation
        yaw = math.atan2(2 * (q.w*q.z + q.x*q.y), 1 - 2 * (q.y*q.y + q.z*q.z))
        trace.add("odom", p.position.x, p.position.y, yaw, twist.linear.x, twist.angular.z)

    node.create_subscription(Odometry, "/odom", on_odom, qos_profile_sensor_data)
    node.create_subscription(Twist, topic, lambda m: trace.add("cmd", m.linear.x, m.angular.z),
                             qos_profile_sensor_data)
    print(f"只读监听 /odom 和 {topic}，最多 60 秒。停止监听不会让车辆停车。",
          file=sys.stderr, flush=True)
    try:
        while rclpy.ok() and time.monotonic() - trace.start < 60:
            rclpy.spin_once(node, timeout_sec=.1)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
        trace.data["topic"] = topic
        trace.save(path)
    return trace.data


def demo():
    rows = []
    for i in range(81):
        t = i / 20
        x = min(.07, max(0., (t - .5) * .1))
        rows.append([t, "odom", x, 0, 0, .1 if .5 < t < 1.2 else 0, 0])
        if i == 4:
            rows.append([t, "cmd", .1, 0])
        if i == 20:
            rows.extend([[t, "reason", "模拟目标停车"], [t, "cmd", 0, 0]])
    return {"source": "demo", "events": rows}


def analyze_pty(runs):
    """复核虚拟串口测试的原始分块，使用每帧最后一个字节的接收时间。"""
    if not isinstance(runs, list) or not runs:
        raise ValueError("需要非空虚拟串口记录列表")
    turn_frame = bytes.fromhex("7b 00 00 00 00 00 00 01 90 ea 7d")
    zero_frame = bytes.fromhex("7b 00 00 00 00 00 00 00 00 7b 7d")
    result = []
    for run in runs:
        if not isinstance(run, dict) or not isinstance(run.get("summary"), dict):
            raise ValueError("缺少测试分组")
        mode = run["summary"].get("mode")
        stop = run.get("requested_s")
        if mode not in ("zero", "loss") or not isinstance(run.get("packets"), list):
            raise ValueError("缺少原始分块或测试类型")
        if type(stop) not in (int, float) or not math.isfinite(stop) or stop < 0:
            raise ValueError("停车或断联计时起点无效")
        buf = bytearray()
        first_zero = None
        moving = zeros = 0
        last = 0.
        for packet in run["packets"]:
            if not isinstance(packet, list) or len(packet) != 2 or not isinstance(packet[1], str):
                raise ValueError("虚拟串口分块格式错误")
            t, raw = packet
            if type(t) not in (int, float) or not math.isfinite(t) or t < last:
                raise ValueError("分块时间无效")
            last = t
            buf.extend(bytes.fromhex(raw))
            end = len(buf) // 11 * 11
            for offset in range(0, end, 11):
                frame = buf[offset:offset + 11]
                if frame == turn_frame:
                    if zeros:
                        raise ValueError("零速之后再次出现转向帧")
                    moving += 1
                elif frame == zero_frame:
                    if first_zero is None:
                        first_zero = t
                    zeros += 1
                else:
                    raise ValueError("出现非预期指令或校验错误")
            del buf[:end]
        if buf or not moving or zeros != 35:
            raise ValueError("记录不完整，需要转向帧及 35 条完整零速帧")
        if first_zero < stop:
            raise ValueError("零速早于计时起点，需检查心跳是否提前中断")
        result.append({"模式": mode, "转向帧数": moving, "零速帧数": zeros,
                       "计时起点到首个零速接收_ms": round((first_zero - stop) * 1000, 3),
                       "首末零速接收间隔_ms": round((last - first_zero) * 1000, 3)})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="分析合成样例")
    mode.add_argument("--read", type=Path, help="离线分析一次动作的 JSON")
    mode.add_argument("--pty", type=Path, help="复核 0.40 rad/s 虚拟串口停车测试 JSON")
    mode.add_argument("--observe", type=Path, help="在 ROS 2 上只读采集至新 JSON 文件")
    parser.add_argument("--topic", default="/cmd_vel", help="实际速度话题，类型为 Twist")
    args = parser.parse_args()
    try:
        if args.pty:
            runs = json.loads(args.pty.read_text(encoding="utf-8"))
            print(json.dumps(analyze_pty(runs), ensure_ascii=False, indent=2))
            return
        if args.observe:
            data = observe(args.observe, args.topic)
        elif args.read:
            data = json.loads(args.read.read_text(encoding="utf-8"))
        else:
            data = demo()
        print(json.dumps(analyze(data), ensure_ascii=False, indent=2))
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
