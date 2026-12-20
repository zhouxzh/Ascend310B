"""Offline checks for the native room graph. No ROS or serial access."""
import ast
from pathlib import Path
import unittest
import sys
import struct
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import yaml

ROOT = Path(__file__).resolve().parents[1]/'ros2/src/ascend_r550_navigation'
sys.path.insert(0, str(ROOT))
from native_room import return_home_requested, valid_depth_cloud


class NativeRoomTest(unittest.TestCase):
    def test_no_custom_action_server_or_motion_generator(self):
        tree = ast.parse((ROOT/'native_room.py').read_text(encoding='utf8'))
        for n in ast.walk(tree):
            if isinstance(n,ast.ImportFrom):
                self.assertNotIn(n.module,('lite_room','tracking','trial','probe'))
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name):
                self.assertNotIn(n.func.id,('ActionServer','FollowPath','ComputePathToPose'))
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='publish':
                publisher = ast.unparse(n.func.value)
                if publisher not in ('imu_pub','bounded_pub','fused_pub','resume_pub'):
                    self.assertEqual(ast.unparse(n.args[0]),'Twist()')

    def test_native_replanning(self):
        tree = ET.parse(ROOT/'config/room.xml')
        self.assertEqual(tree.find('.//ComputePathToPose').get('path'),'{path}')
        self.assertEqual(tree.find('.//FollowPath').get('path'),'{path}')
        recovery = tree.find('.//ReactiveFallback/RoundRobin')
        self.assertEqual([step.tag for step in recovery],
                         ['Sequence','DriveOnHeading','BackUp','Wait'])
        self.assertEqual(recovery.find('DriveOnHeading').get('speed'),'0.05')
        self.assertEqual(recovery.find('BackUp').get('backup_speed'),'0.05')
        self.assertEqual(len(tree.findall('.//ClearEntireCostmap')),4)
        params = yaml.safe_load((ROOT/'config/room.yaml').read_text(encoding='utf8'))
        self.assertIn('backup',params['behavior_server']['ros__parameters']['behavior_plugins'])
        calls = ast.walk(ast.parse((ROOT/'native_room.py').read_text()))
        routed = {call.args[1].value for call in calls if isinstance(call,ast.Call)
                  and isinstance(call.func,ast.Name) and call.func.id=='server'
                  and any(isinstance(a,ast.Constant) and a.value=='cmd_vel:=/room/nav_vel'
                          for a in call.args)}
        self.assertEqual(routed,{'controller_server','behavior_server','velocity_smoother'})
        for behavior in ['Spin']:
            self.assertIsNone(tree.find('.//'+behavior))

    def test_dynamic_scans(self):
        cfg = yaml.safe_load((ROOT/'config/nav.yaml').read_text(encoding='utf8'))
        for name in ('local_costmap','global_costmap'):
            costmap = cfg[name][name]['ros__parameters']
            self.assertIn('obstacles',costmap['plugins'])
            scan = costmap['obstacles']['scan']
            self.assertTrue(scan['marking'] and scan['clearing'])
            self.assertGreaterEqual(scan['raytrace_max_range'],scan['obstacle_max_range'])
        self.assertIn('/nav_scan:=/scan',(ROOT/'native_room.py').read_text())
        track = yaml.safe_load((ROOT/'config/track.yaml').read_text(encoding='utf8'))
        self.assertTrue(track['controller_server']['ros__parameters']['FollowPath']['use_collision_detection'])

    def test_stop_zone_and_velocity_envelope(self):
        params = yaml.safe_load((ROOT/'config/room.yaml').read_text(encoding='utf8'))
        cm = params['collision_monitor']['ros__parameters']
        self.assertEqual(cm['scan']['topic'],'/scan')
        self.assertEqual(cm['polygons'],['FootprintApproach'])
        self.assertNotIn('BodyStop',cm)
        self.assertEqual(cm['FootprintApproach']['action_type'],'approach')
        self.assertEqual(cm['FootprintApproach']['footprint_topic'],'/local_costmap/published_footprint')
        slam = params['slam_toolbox']['ros__parameters']
        goal = params['controller_server']['ros__parameters']['goal_checker']
        self.assertAlmostEqual(goal['xy_goal_tolerance'],.45-.35+slam['resolution'])
        self.assertGreater(slam['minimum_travel_distance'],0.)
        self.assertLess(slam['minimum_time_interval'],slam['transform_timeout'])
        self.assertEqual(cm['cmd_vel_in_topic'],'/room/smoothed')
        self.assertEqual(cm['cmd_vel_out_topic'],'/room/safe_cmd_vel')
        smoother = params['velocity_smoother']['ros__parameters']
        self.assertLess(smoother['velocity_timeout'],.30)
        self.assertEqual(smoother['max_velocity'],[.07,0.,.22])
        self.assertEqual(smoother['min_velocity'],[-.05,0.,-.22])
        driver = (ROOT.parent/'ascend_r550_driver/src/control.cpp').read_text()
        self.assertIn('v.vx >= -.051 && v.vx <= .071 && std::abs(v.wz) <= .221',driver)

    def test_release_configuration(self):
        params = yaml.safe_load((ROOT/'config/room.yaml').read_text(encoding='utf8'))
        track = yaml.safe_load((ROOT/'config/track.yaml').read_text(encoding='utf8'))
        controller = params['controller_server']['ros__parameters']
        follow = track['controller_server']['ros__parameters']['FollowPath']
        planner = track['planner_server']['ros__parameters']['GridBased']
        slam = params['slam_toolbox']['ros__parameters']
        self.assertEqual(controller['controller_frequency'],10.0)
        self.assertEqual(controller['failure_tolerance'],2.5)
        self.assertEqual(controller['FollowPath']['transform_tolerance'],.08)
        self.assertFalse(follow['use_rotate_to_heading'])
        self.assertTrue(follow['allow_reversing'])
        self.assertEqual(planner['motion_model_for_search'],'REEDS_SHEPP')
        self.assertEqual(planner['reverse_penalty'],3.0)
        self.assertEqual(slam['minimum_time_interval'],0.5)
        self.assertEqual(slam['map_update_interval'],4.0)
        self.assertEqual(slam['max_laser_range'],6.0)
        for name in ('global_costmap','local_costmap'):
            self.assertEqual(params[name][name]['ros__parameters']['transform_tolerance'],2.0)

    def test_depth_health(self):
        cloud = SimpleNamespace(
            header=SimpleNamespace(stamp=SimpleNamespace(sec=10,nanosec=0),
                                   frame_id='camera_depth_optical_frame'),
            width=2,height=1,point_step=4,row_step=8,is_bigendian=False,
            fields=[SimpleNamespace(name='z',datatype=7,count=1,offset=0)],
            data=struct.pack('<ff',1.,float('nan')))
        self.assertEqual(valid_depth_cloud(cloud,10_100_000_000,0),(10_000_000_000,.1))
        self.assertIsNone(valid_depth_cloud(cloud,10_100_000_000,10_000_000_000))
        self.assertIsNone(valid_depth_cloud(cloud,11_000_000_000,0))
        cloud.data = struct.pack('<ff',float('nan'),0.)
        self.assertIsNone(valid_depth_cloud(cloud,10_100_000_000,0))

    def test_session_never_rearms_after_driver_disable(self):
        source = (ROOT/'native_room.py').read_text()
        self.assertEqual(source.count("call('/ascend_r550_driver/enable'"),1)
        self.assertNotIn("call('/ascend_r550_driver/clear_fault'",source)

    def test_pause_does_not_request_return(self):
        self.assertFalse(return_home_requested('exploration_paused',False))
        self.assertTrue(return_home_requested('exploration_paused',True))
        self.assertTrue(return_home_requested('exploration_complete',False))
        self.assertFalse(return_home_requested('exploration_in_progress',True))
