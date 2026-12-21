"""Exercise the ROS -> actual serial byte path using only a private PTY."""
import os
import pty
import signal
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool
from std_srvs.srv import SetBool, Trigger
from test_shutdown import IDLE, ZERO, drain

now = time.monotonic


def test():
    master, slave = pty.openpty()
    ground = len(sys.argv) > 2
    room = ground and sys.argv[2]=='room'
    depth = ground and sys.argv[2]=='depth'
    fusion = ground and sys.argv[2]=='fusion'
    args = ['-p', 'calibration_axis:=forward'] if ground else []
    if room:
        args = ['-p','calibration_axis:=room']
    if depth:
        args = ['-p','calibration_axis:=room','-p','depth_only:=true']
    if fusion:
        args = ['-p','calibration_axis:=room','-p','recovery_spin_enabled:=true']
    proc = subprocess.Popen([sys.argv[1], '--ros-args', '-p', 'port:=' + os.ttyname(slave),
                             '-p', 'pty_control:=true', *args], stdout=subprocess.PIPE)
    try:
        assert proc.stdout.readline().strip() == b'R550_READY'
        node = rclpy.create_node('pty_control_test')
        pub = node.create_publisher(Twist, '/cmd_vel', 1)
        lidar = node.create_publisher(LaserScan, '/scan', 1)
        scan = LaserScan()
        scan.header.frame_id = 'laser'
        scan.ranges = [2.] * 200
        scan.angle_min = -3.14159265
        scan.angle_increment = 6.2831853 / 200
        scanning = False
        arm = node.create_client(SetBool, '/ascend_r550_driver/enable')
        clear = node.create_client(Trigger, '/ascend_r550_driver/clear_fault')

        def pump(seconds, goal=None, feedback=True):
            end = now() + seconds
            while now() < end:
                if feedback:
                    os.write(master, IDLE)
                if scanning:
                    scan.header.stamp = node.get_clock().now().to_msg()
                    lidar.publish(scan)
                if goal is not None:
                    pub.publish(goal)
                rclpy.spin_once(node, timeout_sec=.005)
                time.sleep(.035)
            return drain(master)

        def service(client, request):
            assert client.wait_for_service(timeout_sec=2)
            future = client.call_async(request)
            until = now()+2
            while not future.done() and now() < until:
                pump(.04)
            assert future.done()
            return future.result().success

        def clear_after_settle():
            # Reversal protection requires one second without a nonzero command.
            pump(1.05, Twist())
            return service(clear, Trigger.Request())

        enable = SetBool.Request(data=True)
        move = Twist()
        move.linear.x = .5
        forward = bytes.fromhex('7b 00 00 01 f4 00 00 00 00 8e 7d')
        data = pump(2.4, move)
        assert data and data == ZERO * (len(data)//11)
        if ground:
            assert not service(arm, enable)
            scanning = True
            pump(.2)
            move.linear.x = .1
            forward = bytes.fromhex('7b 00 00 00 64 00 00 00 00 1f 7d')
        if fusion:
            select = node.create_client(Trigger,'/ascend_r550_driver/select_navigation')
            # A half sweep still has 100 valid ranges, but cannot refresh the guard.
            scan.ranges = [2.] * 100
            pump(.55)
            assert not service(select,Trigger.Request())
            scan.ranges = [2.] * 200
            pump(.25)
            assert service(select,Trigger.Request())
            assert service(arm,enable)
            pump(.15,Twist())
            turn = Twist()
            turn.angular.z = .18
            data = pump(.25,turn)
            assert any(data[i+3:i+9]==bytes.fromhex('0000000000b4') for i in range(0,len(data),11))
            turn.angular.z = .30
            pump(.15,turn)
            data = pump(.20,Twist())
            assert data and data==ZERO*(len(data)//11)
            node.destroy_node()
            return
        if depth:
            select = node.create_client(Trigger,'/ascend_r550_driver/select_navigation')
            assert not service(select,Trigger.Request())  # physical laser frame rejected
            scan.header.frame_id = 'depth_scan'
            scan.ranges = [1.] * 81
            pump(.25)
            assert service(select,Trigger.Request())
            assert service(arm,enable)
            spin = Twist()
            spin.angular.z = .25
            data = pump(.20,spin)
            assert data and data==ZERO*(len(data)//11)
            pump(.15,Twist())
            data = pump(.25,spin)
            assert any(data[i+3:i+9]==bytes.fromhex('0000000000fa') for i in range(0,len(data),11))
            scan.ranges = [float('nan')] * 81
            pump(.65,Twist())
            forward_depth = Twist()
            forward_depth.linear.x = .05
            data = pump(.25,forward_depth)
            assert data and data==ZERO*(len(data)//11)
            known = node.create_publisher(Bool,'/room/depth_known_clear',1)
            pump(.1,Twist())
            known.publish(Bool(data=True))
            data = pump(.25,forward_depth)
            assert any(data[i+3:i+9]==bytes.fromhex('002800000000') for i in range(0,len(data),11))
            pump(.45,Twist())
            data = pump(.20,forward_depth)
            assert data and data==ZERO*(len(data)//11)
            data = pump(.25,spin)
            assert any(data[i+3:i+9]==bytes.fromhex('0000000000fa') for i in range(0,len(data),11))
            scan.ranges = [1.] * 81
            pump(.20,Twist())
            reverse = Twist()
            reverse.linear.x = -.03
            pump(.20,reverse)
            data = pump(.20,spin)
            assert data and data==ZERO*(len(data)//11)
            node.destroy_node()
            return
        if room:
            assert not service(arm,enable)
            choices = {k:node.create_client(Trigger,'/ascend_r550_driver/select_'+k)
                       for k in ('forward','left','right','track','reverse_track','navigation')}
            for axis in ('forward','left','right','forward'):
                assert service(choices[axis],Trigger.Request())
                assert service(arm,enable)
                pump(.09,Twist())
                assert not service(choices['left'],Trigger.Request())
                cmd = Twist()
                if axis=='forward':
                    cmd.linear.x = .10
                else:
                    cmd.angular.z = .40 if axis=='left' else -.40
                data = pump(.20,cmd)
                offset = 3 if axis=='forward' else 7
                expected = {'left':400,'right':-400,'forward':100}[axis]
                assert any(int.from_bytes(data[i+offset:i+offset+2],'big',signed=True)==expected
                           for i in range(0,len(data),11))
                assert service(arm,SetBool.Request(data=False))
                pump(.25,Twist())
                assert not service(arm,enable)
            assert service(choices['navigation'],Trigger.Request())
            assert service(arm,enable)
            pump(.12,Twist())
            pump(.45)
            nav = Twist()
            nav.angular.z = .020
            data = pump(.20,nav)
            assert data and data==ZERO*(len(data)//11)
            nav.linear.x,nav.angular.z = .07,.22
            # Navigation receives only the final command from Nav2. Scan
            # geometry belongs to Collision Monitor, not the serial driver.
            data = pump(.25,nav)
            assert any(data[i+3:i+9]==bytes.fromhex('0046000000dc') for i in range(0,len(data),11))
            nav.linear.x,nav.angular.z = .10,.40
            data = pump(.25,nav)
            assert any(data[i+3:i+9]==bytes.fromhex('006400000190') for i in range(0,len(data),11))
            pump(.16,Twist())
            data = pump(.18,Twist())
            assert data and data==ZERO*(len(data)//11)
            pump(.18,Twist())
            pump(.20,nav)
            pump(.45)
            data = pump(.20,nav)
            assert data and data==ZERO*(len(data)//11)
            recovery = node.create_client(Trigger,'/ascend_r550_driver/recover_navigation')
            pump(1.05,Twist())
            assert service(recovery,Trigger.Request())
            data = pump(.20,nav)
            assert data and data==ZERO*(len(data)//11)
            pump(.15,Twist())
            data = pump(.20,nav)
            assert any(data[i+3:i+9]==bytes.fromhex('006400000190') for i in range(0,len(data),11))
            pump(.15,Twist())
            alignment = node.create_client(SetBool,'/ascend_r550_driver/align_heading')
            assert service(alignment,SetBool.Request(data=True))
            turn = Twist()
            turn.angular.z = .18
            data = pump(.25,turn)
            assert any(data[i+3:i+9]==bytes.fromhex('0000000000b4') for i in range(0,len(data),11))
            pump(.15,Twist())
            assert service(alignment,SetBool.Request(data=False))
            data = pump(.20,turn)
            assert data and data==ZERO*(len(data)//11)
            assert service(arm,SetBool.Request(data=False))
            pump(1.05,Twist())
            assert not service(recovery,Trigger.Request())
            assert clear_after_settle()
            assert service(choices['reverse_track'],Trigger.Request())
            assert service(arm,enable)
            pump(.10,Twist())
            reverse = Twist()
            reverse.linear.x,reverse.angular.z = -.04,.08
            data = pump(.20,reverse)
            assert any(data[i+3:i+9]==bytes.fromhex('ffd800000050') for i in range(0,len(data),11))
            assert not service(choices['track'],Trigger.Request())
            pump(.15,move)
            data = pump(.20,reverse)
            assert data and data==ZERO*(len(data)//11)
            assert clear_after_settle()
            assert service(choices['track'],Trigger.Request())
            assert service(arm,enable)
            pump(.10,Twist())
            curve = Twist()
            curve.linear.x,curve.angular.z = .08,-.2
            data = pump(.2,curve)
            assert any(data[i+3:i+9]==bytes.fromhex('00500000ff38') for i in range(0,len(data),11))
            curve.linear.x = -.01
            pump(.15,curve)
            data = pump(.35,move)
            assert data and data == ZERO*(len(data)//11)
            assert not service(arm,enable)
            assert clear_after_settle()
            assert service(choices['left'],Trigger.Request())
            assert service(arm,enable)
            pump(.10,Twist())
            assert forward not in pump(.20,move)
            assert not service(choices['forward'],Trigger.Request())
            node.destroy_node()
            return
        for fault in (('overspeed', 'axis', 'scan', 'shutdown') if ground else
                      ('timeout', 'feedback', 'duplicate', 'invalid', 'shutdown')):
            assert service(arm, enable)
            pump(.09, Twist())
            assert forward in pump(.20, move)
            if fault == 'shutdown':
                proc.send_signal(signal.SIGTERM)
                assert proc.wait(timeout=3) == 0
                assert drain(master).endswith(ZERO*3)
                break
            if fault == 'timeout':
                pump(.43)
            if fault == 'scan':
                scanning = False
                pump(.5, move)
                scanning = True
            if fault in ('overspeed', 'axis'):
                bad = Twist()
                bad.linear.x = .101 if fault == 'overspeed' else -.1
                pump(.16, bad)
            if fault == 'feedback':
                pump(.3, move, False)
            if fault == 'duplicate':
                extra = node.create_publisher(Twist, '/cmd_vel', 1)
                pump(.25, move)
                node.destroy_publisher(extra)
            if fault == 'invalid':
                bad = Twist()
                bad.linear.y = .01
                pump(.16, bad)
            data = pump(.35, move)
            assert data and data == ZERO * (len(data)//11), (fault, data.hex())
            assert not service(arm, enable)
            assert clear_after_settle()
        node.destroy_node()
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
        os.close(master)
        os.close(slave)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError("assertions required")
    rclpy.init(args=[])
    try:
        test()
    finally:
        rclpy.shutdown()
