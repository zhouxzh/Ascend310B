"""Offline calibration geometry and safety checks, without ROS."""
import unittest
import numpy as np

from chassis.r550_ground import clearance, integrate, points, OFFSET, signed_word


class GroundGeometry(unittest.TestCase):
    def test_direction_words(self):
        self.assertEqual(list(map(signed_word, ['65136', '65271', '0', '400'])),
                         [-400, -265, 0, 400])
        with self.assertRaises(RuntimeError):
            signed_word('65536')

    def test_intervals(self):
        samples = [[i*.05, 0, .41] for i in range(21)]
        self.assertAlmostEqual(integrate(samples, 0., 1., 2, .01), .4)
        self.assertAlmostEqual(integrate(samples, .5, 1., 2, .01), .2)

    def test_frame(self):
        p = points([1., 2., np.inf], np.array([0., np.pi/2, 0.]))
        np.testing.assert_allclose(p, [[1+OFFSET, 0.], [OFFSET, 2.]])

    def test_obstacle_even_with_rear_observer(self):
        a = np.radians(np.arange(-180, 180))
        r = np.full((3, len(a)), 2.)
        r[:, 300] = .3
        self.assertLess(clearance(r, a, True), .42)
        self.assertGreater(clearance(r, a, True, True), .42)
        r[:, 180] = .24
        self.assertLess(clearance(r, a, True, True), .42)
        self.assertLess(clearance(r, a, False), .4)
        with self.assertRaises(RuntimeError):
            clearance(np.full_like(r, 100.), a, False)
