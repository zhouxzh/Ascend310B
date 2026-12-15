"""固定掌心阈值，分别检查分类变化和重复运行的数值变化。"""

import unittest

import numpy as np

from palmprint_tools.board.check_palm_gate import evaluate


class PalmGatePrecisionTests(unittest.TestCase):
    def test_same_decision_does_not_hide_unstable_logits(self):
        ref = np.array([[1., 0.]])
        result = evaluate(ref, [ref, ref + 2, ref], 0.5)
        self.assertTrue(result["same_decision"])
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["max_abs"], 2.)

    def test_stable_logits_can_still_cross_threshold(self):
        actual = np.array([[-2., 0.]])
        result = evaluate(np.array([[0., 0.]]), [actual, actual], 0.16)
        self.assertFalse(result["same_decision"])
        self.assertEqual(result["changed"], 0)

    def test_rejects_bad_shape_and_nonfinite_values(self):
        ref = np.zeros((1, 2))
        for invalid in (np.zeros(2), np.array([[np.nan, 0]]), np.array([[0, np.inf]])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate(ref, [ref, invalid], .5)
