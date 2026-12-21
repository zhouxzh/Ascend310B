import importlib.util
from pathlib import Path
import functools
import operator


path = Path(__file__).resolve().parents[1] / "scripts/r550_safe_stop.py"
spec = importlib.util.spec_from_file_location("r550_safe_stop", path)
stop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stop)


def test_zero_frame_matches_driver_fixture():
    assert stop.ZERO_FRAME == bytes([0x7b, 0, 0, 0, 0, 0, 0, 0, 0, 0x7b, 0x7d])


def test_feedback_requires_checksum_and_decodes_signed_velocity():
    status = bytearray(24)
    status[0], status[-1] = 0x7b, 0x7d
    status[2:4] = (125).to_bytes(2, "big", signed=True)
    status[6:8] = (-100).to_bytes(2, "big", signed=True)
    status[22] = functools.reduce(operator.xor, status[:22], 0)
    bad = bytearray(status)
    bad[22] ^= 1
    assert stop.feedback_velocities(bad + status) == [(0.125, -0.1)]
