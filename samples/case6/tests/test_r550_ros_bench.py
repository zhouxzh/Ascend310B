import unittest
from unittest.mock import patch
from chassis import r550_ros_bench as bench


class StockDriverTests(unittest.TestCase):
    def test_single_050_trial(self):
        writes = []
        pulses = iter([True,False])
        with patch.object(bench.time,'sleep'):
            self.assertEqual(bench.run_stage(writes.append,lambda:next(pulses),5,'custom50'),'guard')
        self.assertEqual(writes,[.5]+[0.]*20)

    def test_latency_heartbeat(self):
        writes = []
        beats = iter([True,False])
        with patch.object(bench.time,'sleep'):
            self.assertEqual(bench.run_stage(writes.append,lambda:next(beats),5,True),'guard')
        self.assertEqual(writes,[.4]+[0.]*20)
        with self.assertRaises(RuntimeError):
            bench.run_stage(writes.append,lambda:True,3.1,True)

    def test_directions(self):
        for name, v, w in (("forward", .5, 0), ("reverse", -.5, 0),
                           ("left", 0, .5), ("right", 0, -.5)):
            self.assertEqual(tuple(x * .5 for x in bench.AXES[name]), (v, w))
            t = bench.now()
            def check(x, z):
                return bench.guard([(t, (0, 0, 0))], [(t, (x, z))], [(t, 11.3)],
                                   [(t, b"{A4:4:67:0}")], {"imu": 0, "odom": 0}, [],
                                   direction=name)
            self.assertEqual(check(v, w), 4)
            with self.assertRaises(RuntimeError):
                check(-v, -w)

    def test_heartbeat_stop(self):
        writes = []
        pulses = iter([True, False])
        with patch.object(bench.time, "sleep"):
            self.assertEqual(bench.run_stage(writes.append, lambda: next(pulses), 2), "guard")
        self.assertEqual(writes, [.5] + [0.] * 20)

    def test_stage(self):
        writes = []
        self.assertEqual(bench.run_stage(writes.append, lambda: True, .5), "elapsed")
        self.assertEqual(writes[-20:], [0.] * 20)
        self.assertTrue(writes[:-20] and all(v == .5 for v in writes[:-20]))

    def test_error_stop(self):
        writes = []
        def send(v):
            if v:
                raise RuntimeError("publish failed")
            writes.append(v)
        with patch.object(bench.time, "sleep"), self.assertRaises(RuntimeError):
            bench.run_stage(send, lambda: True, 60)
        self.assertEqual(writes, [0.] * 20)
