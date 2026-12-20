"""Round-trip checks for the PGM/YAML exporter used by native_room."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

NAV = Path(__file__).resolve().parents[1] / 'ros2/src/ascend_r550_navigation'
sys.path.insert(0, str(NAV))
from mapping import return_checkpoints, save_grid


class NativeMappingExportTest(unittest.TestCase):
    def test_return_checkpoints_reuse_traversed_route(self):
        poses = [(0.,0.),(1.,0.),(2.,0.),(2.,1.),(1.,1.),(1.,0.),(1.,-1.),(1.,-2.)]
        self.assertEqual(return_checkpoints(poses,(0.,0.)),[(1.,-1.),(1.,0.)])
        self.assertEqual(return_checkpoints([], (0.,0.)),[])
        self.assertEqual(return_checkpoints([(0.,0.),(.1,0.)], (0.,0.)),[])

    def test_save_grid_writes_ros_trinary_pixels(self):
        info = NS(
            width=3,
            height=2,
            resolution=.04,
            origin=NS(position=NS(x=-1., y=-.5), orientation=NS(z=0., w=1.)),
        )
        # ROS OccupancyGrid convention: -1 unknown, 0..19 free, 65..100 occupied.
        data = [0, -1, 100, 50, 10, 80]
        grid = NS(info=info, data=data)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            summary = save_grid(grid, folder, 'map')
            blob = (folder / 'map.pgm').read_bytes()
            header, pixels = blob.split(b'\n255\n', 1)
            self.assertEqual(header, b'P5\n3 2')
            # PGM rows are stored top-down; the ROS grid is bottom-up.
            self.assertEqual(list(pixels), [205, 254, 0, 254, 205, 0])
            self.assertEqual(summary['width'], 3)
            self.assertEqual(summary['height'], 2)
            self.assertEqual(summary['known'], 4)
            self.assertEqual(summary['free'], 2)
            self.assertEqual(summary['occupied'], 2)
            self.assertEqual(summary['resolution'], .04)
            yaml = (folder / 'map.yaml').read_text()
            self.assertIn('resolution: 0.04', yaml)
            self.assertIn('-1.0, -0.5, 0.0', yaml)
            self.assertEqual(blob, (folder / 'map.pgm').read_bytes())


if __name__ == '__main__':
    unittest.main()
