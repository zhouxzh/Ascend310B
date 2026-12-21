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
        self.assertEqual(len(MODELS), 8)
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

    def test_point_tile_equal_counts_preserve_lexicographic_order(self):
        xyz = np.array([[1.1, .1, 0], [.1, 1.1, 0], [1.2, .2, 0], [.2, 1.2, 0]], np.float32)
        rgb = np.zeros((4,3), np.uint8)
        _, first = point_block(xyz, rgb, np.eye(3), 0)
        _, second = point_block(xyz, rgb, np.eye(3), 1)
        np.testing.assert_array_equal(np.unique(first), [1,3])
        np.testing.assert_array_equal(np.unique(second), [0,2])

    def test_pointnet2_query_preserves_first_indices_when_points_coincide(self):
        points = np.zeros((1,9,4096), dtype=np.float32)
        geometry = pointnet2_geometry(points)
        for level in range(1,5):
            expected = np.arange(32, dtype=np.int32)
            np.testing.assert_array_equal(geometry[f'group{level}'][0], expected)
            np.testing.assert_array_equal(geometry[f'interp{level}'][0], [0,1,2])

    def test_instance_peak_ties_keep_first_row_major_center(self):
        try:
            from semantic_postprocess import instance_centers
        except ImportError:
            self.skipTest('OpenCV or SciPy is unavailable')
        heatmap = np.zeros((1,1,48,48), dtype=np.float32)
        heatmap[0,0,16,16:18] = .9
        heatmap[0,0,32,32] = .8
        heatmap[0,0,2,2] = 1.
        np.testing.assert_array_equal(instance_centers(heatmap), [[16,16],[32,32]])

    def test_lidar_area_sampling_keeps_each_scan_in_its_own_row(self):
        from semantic_lidar_geometry import scans_to_cutout
        phi = np.linspace(-np.pi,np.pi,1091,dtype=np.float32)
        scans = np.full((2,len(phi)), 5., np.float32)
        scans[0,100:140] = .2
        scans[1,300:340] = .2
        kwargs = dict(fixed=True, centered=True, window_width=1., window_depth=.5,
                      num_cutout_pts=56, area_mode=True)
        combined = scans_to_cutout(scans,phi,**kwargs)
        for i in range(len(scans)):
            np.testing.assert_array_equal(combined[:,i:i+1], scans_to_cutout(scans[i:i+1],phi,**kwargs))


if __name__ == '__main__':
    unittest.main()
