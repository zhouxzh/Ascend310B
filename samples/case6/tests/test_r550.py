import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from chassis import r550


class R550Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / r550.CONFIG
        self.config.parent.mkdir()
        self.config.write_text(
            "car_mode: mini_diff\nlidar_type: ls_M10P_uart\nimu_mode: stm32\n"
            "x10: {lidar_port: /dev/wheeltec_lidar}\n", encoding="utf-8")

    def test_drive_type(self):
        r550.check_config(self.config)
        self.config.write_text("car_mode: mini_mec", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mini_diff"):
            r550.check_config(self.config)

    def test_archive_rejected_before_write(self):
        output = self.root / "new"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            r550.prepare(self.config, output)
        self.assertFalse(output.exists())

    def test_reject_unknown_driver(self):
        source = self.root / "src/wheeltec_robot.cpp"
        source.parent.mkdir()
        source.write_bytes(b"local changes")
        with self.assertRaisesRegex(ValueError, "源码版本"):
            r550.apply_shutdown_fix(self.root)
        self.assertEqual(source.read_bytes(), b"local changes")

    def test_map_required_only_for_navigation(self):
        self.assertEqual(r550.launch_args("mapping", None)[0], "wheeltec_slam_toolbox")
        path = self.root / "room.yaml"
        path.write_text("image: room.pgm", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "图像"):
            r550.launch_args("navigation", path)
        (self.root / "room.pgm").touch()
        args = r550.launch_args("navigation", path)
        self.assertIn("auto_relocalization:=False", args)
        self.assertIn(f"map:={path.resolve()}", args)

    @patch.dict(os.environ, ROS_DISTRO="humble", ROS_LOCALHOST_ONLY="1")
    @patch("chassis.r550.os.access", return_value=True)
    @patch("chassis.r550.ros")
    def test_preflight(self, ros, access):
        overlay = patch.object(r550, "OVERLAY", self.root / "missing")
        overlay.start()
        self.addCleanup(overlay.stop)
        first, second = Mock(), Mock()
        first.stat.return_value.st_rdev = second.stat.return_value.st_rdev = 1
        with patch.object(r550, "DEVICES", (first, second)):
            second.as_posix.return_value = "/dev/wheeltec_lidar"
            with self.assertRaisesRegex(ValueError, "重复"):
                r550.preflight()
            ros.assert_not_called()
            second.stat.return_value.st_rdev = 2
            for topic in ("/cmd_vel", "/scan", "/odom", "/map"):
                ros.side_effect = lambda *args: topic if args[0] == "topic" else str(self.root)
                with self.assertRaisesRegex(ValueError, topic):
                    r550.preflight()
            ros.side_effect = lambda *args: "" if args[0] == "topic" else str(self.root)
            with patch.object(r550, "OVERLAY", self.root):
                with self.assertRaisesRegex(ValueError, "尚未加载"):
                    r550.preflight()
            r550.preflight()


if __name__ == "__main__":
    unittest.main()
