import unittest

from diagnostics.r550_pi_read import Frames, analyze_bench, parameters, summarize, trace_data, verify


class ReadTests(unittest.TestCase):
    def test_reply_format(self):
        frames = Frames()
        frames.feed(b"{A0:0:79:1}$" + b"{C500:3")
        frames.feed(b"00:300:50}$" + b"{B1:2")
        self.assertEqual(parameters(frames.items), (500, 300, 300, 50))
        self.assertEqual(parameters([(0, b"{C500:300:300}")]), (500, 300, 300, None))

    def test_reject_bad_replies(self):
        valid = (0, b"{C500:300:300:50}")
        for replies in ([], [valid, valid], [(0, b"{C500:300}")], [(0, b"{C500:300:300:}")]):
            with self.subTest(replies=replies), self.assertRaises(RuntimeError):
                parameters(replies)

    def setUp(self):
        self.imu = [(i / 20, (i, 0, 1)) for i in range(100)]
        self.od = [(t, (0., 0.)) for t, _ in self.imu]
        self.volts = [(i, 11.64) for i in range(5)]
        self.frames = [(i / 20, f"{{B{i}:0:1}}".encode()) for i in range(0, 100, 4)]
        self.frames.extend((i / 20, b"{A0:0:79:1}") for i in range(1, 100, 4))

    def test_stationary(self):
        verify(self.frames, self.imu, self.od, self.volts, 5)

    def test_passive_window(self):
        data = trace_data(self.frames + [(4.95, b"{A2:3:78:-7}")], self.imu, self.od,
                          self.volts, [[1., "/cmd_vel", 0., .4]], 2., 5.)
        self.assertEqual(data["ble_cm_s_pct_gz"][-1], [4.95, 2, 3, 78, -7])
        summary = summarize(data)
        self.assertEqual(summary["wheel_peak_cm_s"], [2, 3])
        self.assertEqual(summary["ros_commands"], 0)
        self.assertEqual(summary["odom"]["median_ms"], 50.)
        self.assertEqual(summary["ble_gyro"]["n"], 15)
        self.assertEqual(summary["ble_gyro"]["max_ms"], 200.)
        data["odom"] = []
        with self.assertRaises(RuntimeError):
            summarize(data)

    def test_reject_unreliable_data(self):
        for changes in ({"now": 7}, {"imu": []}, {"imu": [(t + .5, v) for t, v in self.imu]},
                        {"od": self.od + [(5, (0., .1))]}, {"volts": self.volts + [(5, 10.)]},
                        {"frames": self.frames + [(5, b"{A0:1:79:1}")]}):
            args = dict(items=changes.get("frames", self.frames), imu=changes.get("imu", self.imu),
                        odom=changes.get("od", self.od), volts=changes.get("volts", self.volts),
                        now=changes.get("now", 5))
            with self.subTest(keys=list(changes)), self.assertRaises(RuntimeError):
                verify(**args)


class BenchTests(unittest.TestCase):
    def setUp(self):
        self.data = {"trial": {"dry": False, "stop": .299,
                               "writes": [[.1, 400], [.2, 400], [.3, 0], [.4, 0]]},
                     "odom": [[i/20, .02, .25] if 4 <= i <= 10 else [i/20, 0., 0.]
                              for i in range(70)]}

    def test_single_wheel(self):
        summary = analyze_bench(self.data)
        self.assertEqual(summary["estimated_abs_wheel_peaks_m_s"]["0.16"], [0, .04])
        self.assertEqual(summary["onset_s"], .1)
        self.assertEqual(summary["quiet_after_zero_s"], .25)
        self.assertEqual(summary["stop_write_ms"], 1.)

    def test_gap_and_second_command(self):
        del self.data["odom"][6:11]
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            analyze_bench(self.data)
        self.data["trial"]["writes"].append([.5, 400])
        with self.assertRaisesRegex(RuntimeError, "mixed"):
            analyze_bench(self.data)


if __name__ == "__main__":
    unittest.main()
