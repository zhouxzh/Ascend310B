#!/usr/bin/env python3
"""Send zero velocity only to the identified R550 controller."""
import argparse
import fcntl
import functools
import operator
import os
from pathlib import Path
import select
import termios
import time
import tty


PORT = Path("/dev/wheeltec_controller")
BY_ID = Path("/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0002-if00")
# Same frame as ascend_r550_driver/test/fixtures.hpp, encode(Velocity{}).
ZERO_FRAME = bytes.fromhex("7b 00 00 00 00 00 00 00 00 7b 7d")


def verified_port(wait_seconds):
    deadline = time.monotonic() + wait_seconds
    while not PORT.exists() and time.monotonic() < deadline:
        time.sleep(.25)
    device = PORT.resolve(strict=True)
    serial = Path("/sys/class/tty", device.name, "device/../serial").read_text().strip()
    if serial != "0002" or device != BY_ID.resolve(strict=True):
        raise RuntimeError("R550 controller identity mismatch")
    return device


def feedback_velocities(data):
    result = []
    for offset in range(len(data) - 23):
        frame = data[offset:offset + 24]
        if (frame[0] == 0x7b and frame[-1] == 0x7d and
                functools.reduce(operator.xor, frame[:22], 0) == frame[22]):
            result.append(tuple(int.from_bytes(frame[p:p + 2], "big", signed=True) / 1000
                                for p in (2, 6)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait-device", type=float, default=30.)
    args = parser.parse_args()
    fd = os.open(verified_port(args.wait_device),
                 os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
    exclusive = False
    try:
        # Share the native driver's serial ownership rules.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.ioctl(fd, termios.TIOCEXCL)
        exclusive = True
        tty.setraw(fd)
        settings = termios.tcgetattr(fd)
        settings[4] = settings[5] = termios.B115200
        settings[2] &= ~(termios.CSTOPB | termios.CRTSCTS | termios.PARENB | termios.CSIZE)
        settings[2] |= termios.CS8 | termios.CLOCAL | termios.CREAD
        termios.tcsetattr(fd, termios.TCSANOW, settings)
        termios.tcflush(fd, termios.TCIFLUSH)
        feedback = bytearray()
        for _ in range(40):
            remaining = memoryview(ZERO_FRAME)
            deadline = time.monotonic() + .1
            while remaining:
                if not select.select([], [fd], [], max(0., deadline - time.monotonic()))[1]:
                    raise RuntimeError("R550 serial write timeout")
                try:
                    count = os.write(fd, remaining)
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("R550 serial write timeout")
                    continue
                if count == 0:
                    raise RuntimeError("Incomplete R550 zero frame")
                remaining = remaining[count:]
            termios.tcdrain(fd)
            time.sleep(.05)
            try:
                feedback.extend(os.read(fd, 4096))
            except BlockingIOError:
                pass
        velocities = feedback_velocities(feedback)
        if len(velocities) < 10 or any(abs(vx) > .01 or abs(wz) > .04
                                       for vx, wz in velocities[-10:]):
            raise RuntimeError("R550 stop feedback unconfirmed")
        print(f"40 zero frames sent; {len(velocities)} valid feedback frames; stop confirmed")
    finally:
        try:
            if exclusive:
                fcntl.ioctl(fd, termios.TIOCNXCL)
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
