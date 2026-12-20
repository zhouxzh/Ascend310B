"""Humble integration smoke. Only a newly created PTY may receive commands."""
import os
import pty
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

import rclpy
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan
from std_srvs.srv import SetBool

from chassis.r550_heading import Heading


def smoke(axis):
    sign = -1 if axis == "right" else 1
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root/'ros2/src/ascend_r550_driver/test'))
    from test_shutdown import IDLE, ZERO, drain
    master, slave = pty.openpty()
    proc = subprocess.Popen([str(root/'ros2/install/ascend_r550_driver/lib/ascend_r550_driver/r550_driver'),
                             '--ros-args', '-p', 'port:='+os.ttyname(slave), '-p', 'pty_control:=true',
                             '-p', 'calibration_axis:='+axis], stdout=subprocess.PIPE)
    try:
        assert select.select([proc.stdout], [], [], 5)[0]
        assert proc.stdout.readline().strip() == b'R550_READY'
        n = rclpy.create_node('r550_heading_fixture')
        lidar = n.create_publisher(LaserScan, '/scan', 1)
        pub = n.create_publisher(Twist, '/cmd_vel', 1)
        srv = n.create_client(SetBool, '/ascend_r550_driver/enable')
        scan = LaserScan()
        scan.header.frame_id = 'laser'
        scan.ranges = [2.]*500

        def pump(count, speed=None, feedback=True):
            for _ in range(count):
                scan.header.stamp = n.get_clock().now().to_msg()
                lidar.publish(scan)
                if feedback:
                    os.write(master, IDLE)
                if speed is not None:
                    v = Twist()
                    v.angular.z = speed
                    pub.publish(v)
                rclpy.spin_once(n, timeout_sec=.004)
                time.sleep(.035)
            return drain(master)

        pump(60)
        assert srv.service_is_ready()
        result = srv.call_async(SetBool.Request(data=True))
        pump(4, 0.)
        assert result.done() and result.result().success
        h = Heading(90, right=sign < 0)
        for i, angle in enumerate((0, 65, 74, 82)):
            speed = sign*h.update(i*.05, angle, .1)
            raw = pump(5, speed)
            assert len(raw) >= 11 and int.from_bytes(raw[-4:-2], 'big', signed=True) == int(1000*speed)
        assert pump(9, speed, False).endswith(ZERO)
        assert pump(5, sign*.4).endswith(ZERO)
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=3) == 0 and drain(master).endswith(ZERO*3)
        n.destroy_node()
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
        os.close(master)
        os.close(slave)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions disabled')
    rclpy.init(args=[])
    try:
        smoke('left')
        smoke('right')
    finally:
        rclpy.shutdown()
