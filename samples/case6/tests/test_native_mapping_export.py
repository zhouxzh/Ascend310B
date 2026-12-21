"""Round-trip checks for the PGM/YAML exporter used by native_room."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

NAV = Path(__file__).resolve().parents[1] / 'ros2/src/ascend_r550_navigation'
sys.path.insert(0, str(NAV))
from mapping import bounded_strip, strip_viewpoints, known_forward_corridor, merge_depth_projection, return_checkpoints, save_grid
from reference_lidar import rear_wall, LASER_OFFSET


class NativeMappingExportTest(unittest.TestCase):
    def test_strip_limits_only_front_and_rear(self):
        info = NS(width=5,height=5,resolution=1.,origin=NS(position=NS(x=-2.5,y=-2.5)))
        grid = NS(info=info,data=[0]*25)
        bounded = np.asarray(bounded_strip(grid,0.,0.,0.,.5,1.5)).reshape(5,5)
        np.testing.assert_array_equal(bounded,np.tile([100,100,0,0,100],(5,1)))
        rotated = np.asarray(bounded_strip(grid,0.,0.,np.pi/2,.5,1.5)).reshape(5,5)
        np.testing.assert_array_equal(rotated,np.tile([100,100,0,0,100],(5,1)).T)
        circular = np.asarray(bounded_strip(grid,0.,0.,0.,.5,1.5,1.5)).reshape(5,5)
        self.assertEqual(circular[0,2],100)
        self.assertEqual(circular[3,3],0)
        self.assertEqual(grid.data,[0]*25)

    def test_rear_wall_strip_is_three_metres_deep(self):
        y = np.linspace(-.6,.6,25)
        x = -.35+.04*y
        result = rear_wall(np.column_stack((x,y))-LASER_OFFSET)
        self.assertAlmostEqual(result['rear_m']+result['front_m'],3.)
        self.assertAlmostEqual(result['rear_m'],.35,places=3)
        self.assertAlmostEqual(result['yaw_degrees'],np.degrees(np.arctan(-.04)),places=5)

    def test_viewpoints_require_known_free_clearance(self):
        info = NS(width=60,height=60,resolution=.1,origin=NS(position=NS(x=-2.,y=-3.)))
        grid = NS(info=info,data=[0]*3600)
        grid.data = bounded_strip(grid,0.,0.,0.,.35,2.65)
        points = strip_viewpoints(grid,0.,0.,0.,2.65)
        self.assertEqual(len(points),3)
        self.assertGreater(points[0][1],.5)
        self.assertLess(points[2][1],-.5)
        quick = strip_viewpoints(grid,0.,0.,0.,2.65,quick=True)
        self.assertEqual(len(quick),2)
        self.assertGreater(min(np.hypot(*p) for p in quick),1.)
        grid.data = [-1]*3600
        self.assertEqual(strip_viewpoints(grid,0.,0.,0.,2.65),[])

    def test_known_forward_corridor_excludes_unknown_and_occupied(self):
        info = NS(width=40,height=40,resolution=.05,origin=NS(position=NS(x=-1.,y=-1.)))
        grid = NS(info=info,data=[0]*1600)
        self.assertTrue(known_forward_corridor(grid,0.,0.,0.))
        grid.data[20*40+27] = -1
        self.assertFalse(known_forward_corridor(grid,0.,0.,0.))
        grid.data[20*40+27] = 100
        self.assertFalse(known_forward_corridor(grid,0.,0.,0.))

    def test_depth_projection_union_preserves_obstacles_and_rotates(self):
        def grid(data):
            return NS(info=NS(width=2,height=2,resolution=1.,
                              origin=NS(position=NS(x=0.,y=0.))),data=data)
        visual = grid([100,-1,0,-1])
        projection = grid([0,0,-1,100])
        x,y,w,h,data = merge_depth_projection(visual,projection,(0.,0.),0.)
        self.assertEqual((x,y,w,h),(0.,0.,2,2))
        self.assertEqual(data,[100,0,0,100])
        rotated = merge_depth_projection(grid([-1]*4),projection,(2.,0.),np.pi/2)
        self.assertEqual(rotated[:4],(0.,0.,2,2))
        self.assertEqual(rotated[4],[-1,0,100,0])
        # Stale odometry projection must not seal a visually cleared origin.
        conflict = merge_depth_projection(grid([0,-1,-1,100]),grid([100,100,0,0]),(0.,0.),0.)
        self.assertEqual(conflict[4],[0,100,0,100])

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
