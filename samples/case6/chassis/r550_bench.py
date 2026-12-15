"""Single suspended-wheel trial. Default output is a private pseudo-terminal."""
import argparse
import fcntl
import functools
import hashlib
import json
import operator
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import tty

from diagnostics.r550_pi_read import analyze_bench, read, require, summarize

COMMANDS = {"left": (0, 400), "right": (0, -400), "forward": (32, 0), "back": (-32, 0)}
REPORTS = Path("/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/reports")
now = time.monotonic


def frame(v, w):
    data = struct.pack(">BBBhhh", 123, 0, 0, v, 0, w)
    return data + bytes([functools.reduce(operator.xor, data), 125])


def writer(fd, direction):
    """Separate session. A closed pipe, expired pulse or absolute limit ends motion."""
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)
    cmd = COMMANDS[direction]
    writes, errors = [], []

    def send(pair):
        try:
            if os.write(fd, frame(*pair)) == 11:
                writes.append([now(), *pair])
                return True
            errors.append("short write")
        except OSError as exc:
            errors.append(str(exc))
        return False

    reason = "heartbeat_timeout"
    start = last = now()
    print("READY", flush=True)
    try:
        while select.select([0], [], [], .095)[0]:
            data = os.read(0, 256)
            t = now()
            if not data or len(data) % 8:
                reason = "pipe_closed"
                break
            stamps = [v[0] for v in struct.iter_unpack(">Q", data)]
            if 0 in stamps:
                reason = "parent_stop"
                break
            if t - start >= 3.25:
                reason = "absolute_timeout"
                break
            if t - last > .095 or not 0 <= t - stamps[0] / 1e9 <= .060:
                reason = "expired_pulse"
                break
            if not send(cmd):
                reason = "write_failure"
                break
            last = t
    finally:
        stop = now()
        for _ in range(35):
            send((0, 0))
            time.sleep(.04)
        os.close(fd)
        print(json.dumps(dict(writes=writes, errors=errors, writer_reason=reason,
                              writer_stop=stop, ready=start)), flush=True)


def serial_fd(reader):
    path = "/dev/wheeltec_controller"
    target = "/dev/ttyACM1"
    require(os.path.realpath(path) == target, "controller alias changed")
    info = subprocess.check_output(["udevadm", "info", "-q", "property", "-n", path], text=True)
    require("ID_SERIAL_SHORT=0002" in info.splitlines(), "unexpected device")
    owners = subprocess.check_output(["fuser", target], stderr=subprocess.DEVNULL).split()
    require(owners == [str(reader).encode()], "unexpected serial ownership")
    root = Path("/proc") / str(reader)
    handles = [p for p in (root / "fd").iterdir() if os.path.realpath(p) == target]
    require(len(handles) == 1, "unexpected reader handles")
    flags = (root / "fdinfo" / handles[0].name).read_text().split("flags:")[1].split()[0]
    require(int(flags, 8) & os.O_ACCMODE == os.O_RDONLY, "existing writer")
    fd = os.open(target, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(termios.tcgetattr(fd)[5] == termios.B115200, "wrong baud rate")
        return fd
    except BaseException:
        os.close(fd)
        raise


def fault(imu, odom, volts, items, ages, commands, direction):
    t = now()
    if commands:
        return "unexpected_command"
    if (max(t-imu[-1][0], t-odom[-1][0]) > .14 or len(ages) != 2
            or not all(-.05 <= a <= .15 for a in ages.values())):
        return "stale_feedback"
    if t-volts[-1][0] > 1.5 or not 10.8 < volts[-1][1] < 12.7:
        return "voltage"
    if not any(t-s <= .5 and f.startswith(b"{A") for s, f in items[-10:]):
        return "ble_timeout"
    if any(abs(v[2])*.00026644 > .07 for _, v in imu[-4:]):
        return "body_motion"
    for _, (v, w) in odom[-4:]:
        if not (abs(v) <= .045 and abs(w) <= .75):
            return "rate_limit"
        if (direction in ("left", "right") and w * COMMANDS[direction][1] < -32 or
                direction in ("forward", "back") and v * COMMANDS[direction][0] < -.32):
            return "wrong_sign"
    return None


def run(direction, gather, check, odom, reader=None, simulate_loss=False):
    dry = reader is None
    if dry:
        master, fd = pty.openpty()
        tty.setraw(fd)
    else:
        require(not simulate_loss, "loss simulation requires a pseudo-terminal")
        fd = serial_fd(reader)
    try:
        proc = subprocess.Popen(
            [sys.executable, "-Bu", "-c",
             "from chassis.r550_bench import writer; import sys; writer(int(sys.argv[1]),sys.argv[2])",
             str(fd), direction], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            pass_fds=(fd,), start_new_session=True)
    finally:
        os.close(fd)
    reason = "time_limit"
    first = None
    try:
        deadline = now()+3
        while not select.select([proc.stdout], [], [], 0)[0]:
            require(now() < deadline, "writer startup timeout")
            gather(.005)
        require(proc.stdout.readline().strip() == b"READY", "writer startup failed")
        start = now()
        while now()-start < (0.24 if dry else 3.2):
            problem = check()
            if problem:
                reason = problem
                break
            if first is None:
                first = next((t for t, (v, w) in odom if t >= start and
                              (abs(w) > .05 or abs(v) > .005)), None)
            if first is not None and now()-first >= .12:
                reason = "wheel_onset"
                break
            os.write(proc.stdin.fileno(), struct.pack(">Q", time.monotonic_ns()))
            gather(.019)
        if simulate_loss:
            gather(.18)
    except BrokenPipeError:
        reason = "writer_stopped"
    except (Exception, KeyboardInterrupt) as exc:
        reason = "interrupted " + repr(exc)
    finally:
        requested = now()
        try:
            os.write(proc.stdin.fileno(), bytes(8))
        except BrokenPipeError:
            pass
        proc.stdin.close()
    try:
        gather(.05 if dry else 12.)
    except (Exception, KeyboardInterrupt) as exc:
        reason = "tail_interrupted " + repr(exc)
    finally:
        with proc.stdout:
            result = json.loads(proc.stdout.readline())
        proc.wait(timeout=2)
    if result["writer_reason"] != "parent_stop":
        reason = result["writer_reason"]
    result.update(dry=dry, direction=direction, reason=reason, requested=requested,
                  stop=min(requested, result["writer_stop"]), first_response=first)
    if dry:
        raw = bytearray()
        try:
            while select.select([master], [], [], 0)[0]:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                raw.extend(chunk)
        finally:
            os.close(master)
        require(raw == b"".join(frame(v, w) for _, v, w in result["writes"]), "PTY mismatch")
        result["pty_bytes"] = len(raw)
    return result


def live(args):
    import rclpy

    def capture(gather, idle, imu, odom, volts, items, ages, commands):
        def check():
            idle()
            return fault(imu, odom, volts, items, ages, commands, args.direction)
        require(not check(), "preflight failed")
        return run(args.direction, gather, check, odom, args.reader_pid)

    rclpy.init(args=[])
    node = rclpy.create_node("r550_suspended_once")
    try:
        return read(node, observe=True, on_ready=capture)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", choices=COMMANDS)
    parser.add_argument("--suspended", action="store_true", help="physical bench, wheels clear")
    parser.add_argument("--reader-pid", type=int)
    parser.add_argument("--simulate-loss", action="store_true")
    args = parser.parse_args()
    if args.suspended:
        require(args.reader_pid and args.reader_pid > 1 and not args.simulate_loss, "reader PID required")
        require(os.environ.get("ROS_DOMAIN_ID") == "46" and os.environ.get("ROS_LOCALHOST_ONLY") == "1",
                "unexpected ROS session")
        require(REPORTS.resolve(strict=True) == REPORTS, "unexpected report location")
        folder = REPORTS
    else:
        require(args.reader_pid is None, "reader PID is only for physical trials")
        if Path(__file__).resolve().is_relative_to(REPORTS.parents[1]):
            require(REPORTS.resolve(strict=True) == REPORTS, "unexpected report location")
            folder = REPORTS
        else:
            folder = Path(__file__).resolve().parents[3] / "tmp" / "case6-bench"
            folder.mkdir(parents=True, exist_ok=True)
    name = f"r550-{args.direction}-{time.time_ns()}.json"
    path = folder / name
    print(path, flush=True)
    with path.open("x") as out:
        try:
            if args.suspended:
                data = live(args)
            else:
                trial = run(args.direction, time.sleep, lambda: None, [], simulate_loss=args.simulate_loss)
                data = dict(version=2, trial=trial)
        except BaseException as exc:
            json.dump(dict(error=repr(exc), direction=args.direction), out)
            raise
        data["source_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        data["diagnostics_sha256"] = hashlib.sha256(
            (Path(__file__).resolve().parents[1] / "diagnostics/r550_pi_read.py").read_bytes()
        ).hexdigest()
        if args.suspended:
            try:
                data["summary"] = summarize(data)
                data["summary"]["bench"] = analyze_bench(data)
            except (RuntimeError, ValueError) as exc:
                data["review_required"] = str(exc)
        json.dump(data, out, allow_nan=False)
    trial = data["trial"]
    print("sha256", hashlib.sha256(path.read_bytes()).hexdigest())
    print(trial["reason"], len(trial["writes"]), trial["errors"], flush=True)
    require(not trial["errors"] and sum(r[1:] == [0, 0] for r in trial["writes"]) == 35,
            "check drive power immediately: zero write failure")
    if args.suspended:
        print(json.dumps(data.get("summary")))
        if "review_required" in data:
            raise SystemExit("Review required: " + data["review_required"])
        if trial["reason"] != "wheel_onset":
            raise SystemExit("Review required: " + trial["reason"])
    else:
        require(len(trial["writes"]) > 35, "no simulated motion")
        require(trial["writer_reason"] == ("heartbeat_timeout" if args.simulate_loss else "parent_stop"),
                "unexpected dry-run stop")


if __name__ == "__main__":
    main()
