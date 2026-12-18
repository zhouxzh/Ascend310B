import sys
import time
import unittest
from unittest.mock import patch

from diagnostics.r550_pi_read import analyze_bench

if sys.platform.startswith("linux"):
    from chassis import r550_bench as bench


class Records(unittest.TestCase):
    def test_late_right_response(self):
        rows = [[i/20, 0., 0.] for i in range(75)]
        rows[4] = [.2, -.02, .25]
        rows[20] = [1., .02, .25]
        data = dict(odom=rows, trial=dict(writes=[[.1, 400], [.3, 0]], dry=False, stop=.299),
                    ble_cm_s_pct_gz=[[.25, 4, 0, 78, 0], [1.1, 0, 4, 78, 0]])
        wheels = analyze_bench(data)["wheels_relative_to_zero"]
        self.assertEqual(wheels["left"]["first_s"], -.1)
        self.assertFalse(wheels["left"]["first_seen_after_zero"])
        self.assertEqual(wheels["right"]["first_s"], .7)
        self.assertEqual(wheels["right"]["first_ble_s"], .8)
        self.assertTrue(wheels["right"]["first_seen_after_zero"])

    def test_four_directions(self):
        for name, v, w in (("right", 0, -400), ("left", 0, 400),
                           ("forward", 32, 0), ("back", -32, 0), ("left-extended", 0, 500)):
            with self.subTest(direction=name):
                writes = [[.1, v, w]] + [[.3+i*.04, 0, 0] for i in range(35)]
                trial = dict(writes=writes, stop=.299, dry=False, direction=name, errors=[])
                data = dict(version=2, trial=trial,
                            odom=[[i/20, v/1000, w/1000] if 4 <= i <= 10 else [i/20, 0, 0]
                                  for i in range(70)])
                self.assertEqual(analyze_bench(data)["direction"], name)
                writes.pop()
                with self.assertRaisesRegex(RuntimeError, "incomplete writes"):
                    analyze_bench(data)
                writes.append([2., v, w])
                with self.assertRaisesRegex(RuntimeError, "mixed"):
                    analyze_bench(data)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux pseudo-terminal required")
class WriterTests(unittest.TestCase):
    def test_paired_stage(self):
        for v, stop in ((0., "wheel_onset"), (-.04, "missing_paired_feedback")):
            odom = []
            def check():
                odom.append((time.monotonic(), (v, .5)))
            result = bench.run("left-extended", time.sleep, check, odom, stage=1)
            self.assertEqual(result["reason"], stop)
            self.assertEqual(sum(not any(r[1:]) for r in result["writes"]), 35)
        with self.assertRaisesRegex(RuntimeError, "invalid bench stage"):
            bench.run("left-extended", time.sleep, check, odom, stage=61)

    def test_minute_is_pty_only(self):
        with patch.object(bench, "serial_fd") as op:
            with self.assertRaisesRegex(RuntimeError, "requires a PTY"):
                bench.run("left-extended", time.sleep, lambda: None, [], reader=123, minute_pty=True)
            op.assert_not_called()

    def test_extended_onset(self):
        odom = []
        def check():
            if not odom:
                odom.append((time.monotonic(), (0, .15)))
        trial = bench.run("left-extended", time.sleep, check, odom)
        self.assertEqual(trial["reason"], "wheel_onset")
        self.assertGreaterEqual(trial["requested"] - trial["first_response"], .50)
        self.assertTrue(all(row[1:] == [0, 500] for row in trial["writes"][:-35]))
        self.assertTrue(all(row[1:] == [0, 0] for row in trial["writes"][-35:]))

    def test_late_response_review(self):
        wheel = dict(first_s=-.1, first_seen_after_zero=False, first_ble_s=.1)
        wheels = dict(left=wheel, right=wheel.copy())
        data = dict(trial=dict(writes=[[0, 0, 400], [1, 0, 0]]),
                    summary=dict(bench=dict(motion_writes=1, wheels_relative_to_zero=wheels)),
                    odom=[[1, 0, .3], [13, 0, 0]])
        bench.review_motion(data)
        self.assertNotIn("review_required", data)
        wheels["right"].update(first_s=10.868, first_seen_after_zero=True, first_ble_s=None)
        data["odom"][1:] = [[11.868, -.003, -.04], [12.97, 0, 0]]
        bench.review_motion(data)
        for issue in ("short post-stop", "right missing or late", "right missing BLE", "quiet interval"):
            self.assertIn(issue, data["review_required"])

    def test_pty(self):
        cases = [("left", False), ("right", False), ("forward", False), ("back", False),
                 ("right", True)]
        for name, loss in cases:
            with self.subTest(name=name, loss=loss):
                trial = bench.run(name, time.sleep, lambda: None, [], simulate_loss=loss)
                writes = trial["writes"]
                self.assertGreater(len(writes), 35)
                self.assertEqual(trial["pty_bytes"], len(writes)*11)
                self.assertEqual(trial["writer_reason"], "heartbeat_timeout" if loss else "parent_stop")
                self.assertTrue(all(tuple(r[1:]) == bench.COMMANDS[name] for r in writes[:-35]))
                self.assertTrue(all(r[1:] == [0, 0] for r in writes[-35:]))
                packet = bench.frame(*bench.COMMANDS[name])
                self.assertEqual(packet[:3], b"\x7b\x00\x00")
                self.assertEqual(packet[-1], 125)
                checksum = 0
                for b in packet[:-1]:
                    checksum ^= b
                self.assertEqual(checksum, 0)
                expected = {"left": "000000000190", "right": "00000000fe70",
                            "forward": "002000000000", "back": "ffe000000000"}
                self.assertEqual(packet[3:9].hex(), expected[name])

    def test_conflict(self):
        with patch.object(bench.os.path, "realpath", return_value="/dev/ttyACM1"), \
                patch.object(bench.subprocess, "check_output", side_effect=[
                    "ID_SERIAL_SHORT=0002", b"123 456"]), patch.object(bench.os, "open") as op:
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                bench.serial_fd(123)
            op.assert_not_called()

    def test_protocol_limit(self):
        for mm_s, expected in ((45, None), (46, "rate_limit"), (-45, None), (-46, "rate_limit")):
            v = bench.struct.unpack("f", bench.struct.pack("f", mm_s / 1000))[0]
            t = time.monotonic()
            result = bench.fault([(t, (0, 0, 0))], [(t, (v, 0))], [(t, 11.6)],
                                 [(t, b"{A")], {"imu": 0, "odom": 0}, [],
                                 "forward" if mm_s > 0 else "back")
            self.assertEqual(result, expected)

    def test_feedback_loss(self):
        t = time.monotonic()
        imu = [(t, (0, 0, 0))]
        def check():
            return bench.fault(imu, [(t, (0, 0))], [(t, 11.6)], [(t, b"{A0:0:78:0}")],
                               {"imu": 0, "odom": 0}, [], "left")
        self.assertIsNone(check())
        trial = bench.run("left", time.sleep, check, [])
        self.assertEqual(trial["reason"], "stale_feedback")
        self.assertEqual(sum(not any(r[1:]) for r in trial["writes"]), 35)
