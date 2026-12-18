"""Exercise the installed ROS driver against a private PTY, never a chassis."""
import argparse
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import time
import tty

STOP = b"\x7b" + bytes(8) + b"\x7b\x7d"
IDLE = b"\x7b" + bytes(21) + b"\x7b\x7d"


def trial(binary, sig, stream):
    master, slave = pty.openpty()
    try:
        tty.setraw(slave)
        with subprocess.Popen(
            [str(binary), "--ros-args", "-p", "usart_port_name:=" + os.ttyname(slave),
             "-p", "car_mode:=mini_diff", "-r", "/cmd_vel:=/shutdown_test/unused"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            env=dict(os.environ, ROS_LOCALHOST_ONLY="1", ROS_DOMAIN_ID="86",
                     RCUTILS_COLORIZED_OUTPUT="0"),
        ) as proc:
            try:
                log = b""
                end = time.monotonic() + 10
                while b"serial port opened" not in log:
                    if proc.poll() is not None or time.monotonic() >= end:
                        raise RuntimeError("driver startup failed: " + log.decode(errors="replace"))
                    if select.select([proc.stdout], [], [], .2)[0]:
                        log += os.read(proc.stdout.fileno(), 4096)
                if stream:
                    for _ in range(5):
                        os.write(master, IDLE)
                        time.sleep(.05)
                else:
                    time.sleep(.1)
                start = time.monotonic()
                proc.send_signal(sig)
                if stream:
                    # Complete a pending read after the signal, as a real controller does.
                    time.sleep(.025)
                    os.write(master, IDLE)
                log += proc.communicate(timeout=5)[0]
                elapsed = time.monotonic() - start
                sent = bytearray()
                while select.select([master], [], [], .05)[0]:
                    sent.extend(os.read(master, 4096))
                errors = [line for line in log.decode(errors="replace").splitlines()
                          if any(s in line for s in ("[ERROR]", "[FATAL]", "context is not valid"))]
                ok = (proc.returncode == 0 and sent.startswith(STOP) and
                      b"Shutting down" in log and not errors)
                print(sig.name, "stream" if stream else "silent", proc.returncode,
                      round(elapsed, 3), sent.hex(), errors, flush=True)
                return ok
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    finally:
        os.close(master)
        os.close(slave)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--repeat", type=int, default=1, choices=range(1, 11))
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    if binary.name != "wheeltec_robot_node":
        parser.error("expected wheeltec_robot_node")
    results = [trial(binary, sig, stream) for _ in range(args.repeat)
               for stream in (True, False) for sig in (signal.SIGINT, signal.SIGTERM)]
    print("passed", sum(results), "of", len(results))
    raise SystemExit(int(not all(results)))


if __name__ == "__main__":
    main()
