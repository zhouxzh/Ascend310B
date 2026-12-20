"""Regression tests for teaching model mode selection and CPU geometry."""
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'vision'))
from semantic_models import MODELS, validate_sensor
from semantic_point_geometry import point_block, pointnet2_geometry


class SemanticModelsTest(unittest.TestCase):
    def test_sensor_contract(self):
        self.assertEqual(len(MODELS), 7)
        for name, (mode, *_rest) in MODELS.items():
            validate_sensor(name, 'fusion')
            validate_sensor(name, 'lidar', perception_rgbd=True)
            with self.assertRaises(ValueError):
                validate_sensor(name, 'lidar' if mode == 'rgbd' else 'depth')

    def test_point_block_and_explicit_geometry(self):
        rng = np.random.default_rng(1)
        xyz = rng.uniform(0, .9, (1000,3)).astype(np.float32)
        rgb = np.zeros((len(xyz),3), dtype=np.uint8)
        points, indices = point_block(xyz, rgb, np.eye(3))
        self.assertEqual(points.shape, (1,9,4096))
        self.assertEqual(len(np.unique(indices)), len(xyz))
        self.assertTrue(np.isfinite(points).all())
        inputs = pointnet2_geometry(points)
        self.assertEqual(len(inputs), 16)
        for i, (previous, count) in enumerate(zip((4096,1024,256,64),(1024,256,64,16)),1):
            self.assertEqual(inputs[f'group{i}'].shape, (count,32))
            self.assertEqual(inputs[f'offset{i}'].shape, (1,3,32,count))
            self.assertEqual(inputs[f'interp{i}'].shape, (previous,3))
            self.assertEqual(inputs[f'weights{i}'].shape, (1,1,previous,3))
            self.assertTrue((inputs[f'group{i}'] < previous).all())
            self.assertTrue((inputs[f'interp{i}'] < count).all())
            np.testing.assert_allclose(inputs[f'weights{i}'].sum(-1), 1., atol=1e-6)


if __name__ == '__main__':
    unittest.main()
