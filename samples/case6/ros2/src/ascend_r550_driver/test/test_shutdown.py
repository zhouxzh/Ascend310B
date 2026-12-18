"""Run each Humble lifecycle in its own process with an isolated PTY."""
import os
import pty
import select
import signal
import subprocess
import sys
import time

IDLE = bytes.fromhex("7b 00 0000 0000 0000 0000 0000 4000 0000 0000 0000 2ee0 f5 7d")
ZERO = bytes.fromhex("7b 00 00 0000 0000 0000 7b 7d")


def drain(fd):
    data = bytearray()
    while select.select([fd], [], [], 0)[0]:
        data.extend(os.read(fd, 4096))
    return data


def run(sig, stream, control=True):
    master, slave = pty.openpty()
    path = os.ttyname(slave)
    args = [sys.argv[1], "--ros-args", "-p", "port:=" + path]
    if control:
        args.extend(["-p", "pty_control:=true"])
    try:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            try:
                assert select.select([proc.stdout], [], [], 6)[0], "startup timeout"
                line = proc.stdout.readline()
                assert line.strip() == b"R550_READY", line
                for _ in range(4):
                    if stream:
                        os.write(master, IDLE)
                    time.sleep(0.05)
                before = drain(master)
                proc.send_signal(sig)
                output = proc.communicate(timeout=3)[0]
                assert proc.returncode == 0, output
                assert b"context" not in output.lower() and b"ERROR" not in output, output
                assert (b"valid=4 " if stream else b"valid=0 ") in output, output
                tail = drain(master)
                if control:
                    assert len(before) >= 11 and len(tail) >= 33
                    for data in (before, tail):
                        assert data == ZERO * (len(data) // 11), data.hex()
                else:
                    assert not before and not tail
                os.close(os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK))
                print(sig.name, "stream" if stream else "silent", "tail", len(tail), flush=True)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    finally:
        os.close(slave)
        os.close(master)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    run(signal.SIGINT, True, False)
    for stop in (signal.SIGINT, signal.SIGTERM):
        for streaming in (True, False):
            for _ in range(3):
                run(stop, streaming)
