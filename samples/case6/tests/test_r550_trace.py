import math
import unittest

from diagnostics.r550_trace import analyze, analyze_pty, demo


class PtyTests(unittest.TestCase):
    turn = "7b0000000000000190ea7d"
    zero = "7b00000000000000007b7d"

    def record(self, payload):
        return [{"summary": {"mode": "zero"}, "requested_s": .2,
                 "packets": [[.1, self.turn + self.turn[:8]],
                             [.201, self.turn[8:] + payload]]}]

    def test_fragmented_and_coalesced_frames(self):
        row, = analyze_pty(self.record(self.zero * 35))
        self.assertEqual(row["转向帧数"], 2)
        self.assertEqual(row["计时起点到首个零速接收_ms"], 1)

    def test_reject_bad_trace(self):
        for data in (self.zero * 34, self.zero * 35 + "7b", self.zero * 35 + self.turn,
                     self.zero[:-4] + "007d" + self.zero * 34):
            with self.subTest(data=data), self.assertRaises(ValueError):
                analyze_pty(self.record(data))


class TraceTests(unittest.TestCase):
    def test_timeline(self):
        result = analyze(demo())
        self.assertEqual(result["指令至起步判据_s"], .35)
        self.assertEqual(result["零速至末段静止开始_s"], .2)
        self.assertEqual(result["零速后变化估计_cm"], 2)
        self.assertEqual(result["停稳累计_cm"], 7)

    def test_reverse(self):
        data = demo()
        for row in data["events"]:
            if row[1] == "odom":
                row[2] *= -1
                row[5] *= -1
            if row[1] == "cmd":
                row[2] *= -1
        result = analyze(data)
        self.assertEqual(result["动作"], "倒车")
        self.assertEqual(result["停稳累计_cm"], -7)

    def test_turn_wrap_and_late_motion(self):
        data = demo()
        for row in data["events"]:
            if row[1] == "odom":
                row[4] = math.remainder(math.radians(179 + 100 * row[2]), math.tau)
                row[5], row[6] = 0, row[5]
                if 1.5 <= row[0] < 2:
                    row[6] = .05
            if row[1] == "cmd":
                row[2], row[3] = 0, row[2]
        result = analyze(data)
        self.assertEqual(result["停稳累计_度"], 7)
        self.assertEqual(result["零速后变化估计_度"], 2)
        self.assertEqual(result["零速至末段静止开始_s"], 1)

    def test_missing_evidence(self):
        for kind in ("cmd", "odom"):
            data = demo()
            data["events"] = [r for r in data["events"] if r[1] != kind]
            with self.assertRaises(ValueError):
                analyze(data)
        data = demo()
        data["events"] = [r for r in data["events"] if r[0] < .6 or r[0] > .9]
        with self.assertRaisesRegex(ValueError, "间隔"):
            analyze(data)

    def test_one_action_only(self):
        data = demo()
        data["events"].append([4, "cmd", .06, 0])
        with self.assertRaisesRegex(ValueError, "多个动作"):
            analyze(data)

    def test_invalid_or_unfinished(self):
        for value in (math.nan, .1):
            data = demo()
            data["events"][-1][5] = value
            with self.assertRaises(ValueError):
                analyze(data)

    def test_no_response(self):
        data = demo()
        for row in data["events"]:
            if row[1] == "odom":
                row[2] = row[5] = 0
        self.assertIsNone(analyze(data)["指令至起步判据_s"])
