"""Static contract checks for the opt-in dual-resolution desktop mapping path."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]/'ros2'


class HybridMappingTest(unittest.TestCase):
    def test_hybrid_relay_is_one_way_and_does_not_export_control(self):
        relay = ROOT/'rviz/hybrid_relay.py'
        text = relay.read_text(encoding='utf8')
        ast.parse(text)
        for forbidden in ('cmd_vel', 'NavigateToPose', 'clear_fault', 'select_navigation',
                          'set_parameters', '/enable'):
            self.assertNotIn(forbidden, text)
        for required in ('compressedDepth', 'CameraInfo', '/tf', '/tf_static',
                         '/room/fused_map', '/local_costmap/costmap'):
            self.assertIn(required, text)

    def test_opt_in_depth_branch_keeps_nav_cloud_and_rgb_modes(self):
        launch = (ROOT/'astra_preview/preview.launch.py').read_text(encoding='utf8')
        ast.parse(launch)
        self.assertIn('publish_depth_preview', launch)
        self.assertIn('depth_preview_hz', launch)
        self.assertIn('/camera/hd/depth/image_raw/compressedDepth', launch)
        self.assertIn('publish_previews', launch)
        native = (ROOT/'src/ascend_r550_navigation/native_room.py').read_text(encoding='utf8')
        self.assertIn("'--hybrid-3d'", native)
        self.assertIn("'--hd-depth-hz'", native)
        self.assertIn('publish_depth_preview:=true', native)

    def test_desktop_image_has_mapping_nodes_and_entry(self):
        dockerfile = (ROOT/'astra_preview/Dockerfile').read_text(encoding='utf8')
        for package in ('ros-humble-image-proc', 'ros-humble-depth-image-proc',
                        'ros-humble-octomap-server'):
            self.assertIn(package, dockerfile)
        entry = (ROOT/'rviz/run_live.sh').read_text(encoding='utf8')
        for required in ('--hybrid', 'hybrid_relay.py', 'HYBRID_DECIMATION',
                         'HYBRID_OCTOMAP_RES', 'HYBRID_OUTPUT_DIR'):
            self.assertIn(required, entry)
        relay = (ROOT/'rviz/hybrid_relay.py').read_text(encoding='utf8')
        for required in ('crop_decimate_node', 'point_cloud_xyz_node',
                         'octomap_server_node', 'octomap_saver_node'):
            self.assertIn(required, relay)


if __name__ == '__main__':
    unittest.main()
