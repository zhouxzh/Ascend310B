import unittest

from diagnostics.r550_static import review


class StaticTests(unittest.TestCase):
    def test_missing_and_publisher(self):
        result = review(dict(start=0, seconds=60, pubs=1, tf={}, events={}))
        self.assertIn('missing /scan', result['issues'])
        self.assertIn('velocity publisher present', result['issues'])
        self.assertIsNone(result['yaw_change_deg'])

    def test_wrap_and_tail_gap(self):
        events = {'/odom_combined': [[0., .01, 0, 0, 0, 0, 3.14],
                                     [.05, .02, 0, 0, 0, 0, -3.14]]}
        result = review(dict(start=0, seconds=1, pubs=0, tf={}, events=events))
        self.assertAlmostEqual(result['yaw_change_deg'], .1825, places=3)
        self.assertIn('gap >150 ms /odom_combined', result['issues'])
