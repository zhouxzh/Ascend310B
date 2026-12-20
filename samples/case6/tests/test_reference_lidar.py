import sys
from pathlib import Path
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]/'ros2/src/ascend_r550_navigation'
sys.path.insert(0,str(ROOT))
from reference_lidar import LASER_OFFSET, register, rotation
from resource_sample import descendants


class ReferenceLidarTest(unittest.TestCase):
    def test_registration_recovers_independent_relative_pose(self):
        rng = np.random.default_rng(17)
        original = rng.uniform([-1.5,-1.],[2.,1.5],size=(100,2))
        R = rotation(.35)
        translation = np.array([.20,-.12])
        moved = (original-translation)@R
        expected = LASER_OFFSET+translation-R@LASER_OFFSET
        result = register(original,moved)
        self.assertAlmostEqual(result['x_m'],expected[0],places=2)
        self.assertAlmostEqual(result['y_m'],expected[1],places=2)
        self.assertAlmostEqual(result['yaw_degrees'],np.degrees(.35),places=1)
        self.assertGreater(result['matched_fraction'],.95)

    def test_resource_tree_counts_descendants(self):
        self.assertEqual(descendants({1:(0,1,1),2:(1,2,1),3:(2,2,1),9:(0,0,0)},{1}),
                         {1,2,3})
