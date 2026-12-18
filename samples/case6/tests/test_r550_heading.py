import unittest

from chassis.r550_heading import Heading


class TestHeading(unittest.TestCase):
    def test_right_rebound_before_old_slowdown(self):
        h = Heading(90,right=True,adaptive=True)
        for row in [(0.,58.,.1),(.05,59.,.25),(.10,61.39,.503)]:
            h.update(*row)
        self.assertTrue(h.stopped)
        self.assertLessEqual(h.history[-1][5],50.81)
    def test_terminal_reacceleration(self):
        for right in (False,True):
            h = Heading(90,right=right,adaptive=True)
            rows = [(0,35,1.33),(.06,63.3,.49),(.11,68.3,.38),
                    (.16,70.3,.26),(.22,71.2,.23),(.27,72,.26),
                    (.30,72.2,.32),(.35,73.1,.35)]
            values = [h.update(*row) for row in rows]
            self.assertEqual(values,sorted(values,reverse=True))
            self.assertGreater(values[5],0)
            self.assertEqual(values[-2:],[0.,0.])
            self.assertLessEqual(h.history[-1][1],73.1)
            self.assertEqual(h.history[-1][6],'stop')

    def test_steady_or_falling_speed_does_not_trigger_rebound(self):
        h = Heading(90,adaptive=True)
        for row in [(0.,34.,1.3),(.05,68.,.46),(.10,70.,.39),(.15,71.,.35)]:
            self.assertGreater(h.update(*row),0)
        self.assertEqual(h.update(.20,82.,.3),0)

    def test_gradual_recovery(self):
        h = Heading(90,adaptive=True)
        for row in [(0.,35.,1.38),(.05,73.96,.36),(.10,75.14,.403),(.15,76.36,.441)]:
            self.assertGreater(h.update(*row),0)

    def test_right40_only(self):
        with self.assertRaises(ValueError):
            Heading(40)
        h = Heading(40, right=True)
        self.assertEqual(h.update(0., 0., 0.), .4)
        self.assertLess(h.update(.05, 12., .65), .4)
        self.assertEqual(h.update(.10, 30., .55), 0.)
        self.assertEqual(h.update(.15, 25., 0.), 0.)

    def test_right_compensation_only_for_short_turns(self):
        h = Heading(90, right=True)
        self.assertGreater(h.update(0., 75., .4), 0.)
        self.assertEqual(h.update(.05, 81., .4), 0.)
        self.assertEqual(h.update(.10, 78., .1), 0.)
        left, right = Heading(180), Heading(180, right=True)
        for i, angle in enumerate((0., 145., 165., 177.)):
            self.assertEqual(left.update(.05*i, angle, .4), right.update(.05*i, angle, .4))
        self.assertEqual(left.history, right.history)

    def test_both_targets(self):
        for target in (90, 180):
            h = Heading(target)
            rates = [h.update(i*.05, target-left, .2)
                     for i, left in enumerate((target, 41, 24, 15, 1, 6))]
            self.assertEqual(rates[:2], [.4, .4])
            self.assertTrue(.265 <= rates[2] <= .385)
            self.assertTrue(.185 <= rates[3] <= (.365 if target == 90 else .305))
            self.assertEqual(rates[-2:], [0., 0.])

    def test_no_stiction_restart(self):
        h = Heading(90)
        for i in range(12):
            speed = h.update(i*.05, 76., 0.)
        self.assertEqual(speed, 0.)
        self.assertEqual(h.history[-1][6], 'stall')
        self.assertEqual(Heading(90).update(0., 88., 0.), 0.)

    def test_stale_or_invalid(self):
        for t, rate in [(.16, .1), (.05, float('nan')), (.05, 1.7), (0., .2)]:
            h = Heading(90)
            h.update(0., 0., 0.)
            with self.assertRaises(ValueError):
                h.update(t, 1., rate)
            self.assertEqual(h.update(.2, 2., 0.), 0.)

    def test_rate_changes_stop_point(self):
        slow, fast = Heading(90), Heading(90)
        self.assertGreater(slow.update(.1, 76., .05), 0.)
        self.assertEqual(fast.update(.1, 76., .45), 0.)

    def test_peak_frozen_after_cruise(self):
        for peak, should_stop in ((.7, True), (1.15, False)):
            h = Heading(90)
            h.update(0., 15., peak)
            h.update(.05, 64., 1.3)
            self.assertEqual(h.entry_peak, peak)
            self.assertEqual(h.update(.10, 76., .32) == 0., should_stop)
            self.assertEqual(h.update(.15, 85., .32), 0.)
