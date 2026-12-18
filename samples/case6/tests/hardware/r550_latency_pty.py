"""Compare the two installed Humble binaries with synthetic feedback on private PTYs."""
import json
import os
from pathlib import Path
import pty
import signal
import subprocess
import sys
import time
import tty

import rclpy
from geometry_msgs.msg import Twist
from std_srvs.srv import SetBool

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ros2/src/ascend_r550_driver/test'))
from test_shutdown import IDLE, ZERO, drain

clock = time.monotonic
LEFT = bytes.fromhex('7b 00 00 00 00 00 00 01 90 ea 7d')


def trial(stock):
    fd, slave = pty.openpty()
    tty.setraw(slave)
    path = os.ttyname(slave)
    topic = '/latency_fixture_%d_%d' % (os.getpid(),stock)
    if stock:
        exe = ROOT/'ros2_ws/install/turn_on_wheeltec_robot/lib/turn_on_wheeltec_robot/wheeltec_robot_node'
        args = ['usart_port_name:='+path,'-p','car_mode:=mini_diff']
    else:
        exe = ROOT/'ros2/install/ascend_r550_driver/lib/ascend_r550_driver/r550_driver'
        args = ['port:='+path,'-p','pty_control:=true']
    node = rclpy.create_node('latency_fixture')
    pub = node.create_publisher(Twist,topic,1)
    srv = node.create_client(SetBool,'/ascend_r550_driver/enable')
    proc = subprocess.Popen([str(exe),'--ros-args','-p',*args,'-r','/cmd_vel:='+topic],
                            stdout=subprocess.DEVNULL)
    events = []
    data = b''
    next_rx = clock()

    def pump(seconds, value=None):
        nonlocal data,next_rx
        start = clock()
        send_at = start
        while clock()-start<seconds:
            assert proc.poll() is None
            if clock()>=next_rx:
                os.write(fd,IDLE)
                next_rx = clock()+.05
            if value is not None and clock()>=send_at:
                assert pub.get_subscription_count()==1
                msg = Twist()
                msg.angular.z = value
                pub.publish(msg)
                send_at = clock()+.1
            rclpy.spin_once(node,timeout_sec=.001)
            data += drain(fd)
            while len(data)>=11:
                events.append((clock(),data[:11]))
                data = data[11:]
        return start
    try:
        pump(3.)
        assert path in [os.path.realpath(f) for f in Path('/proc/%d/fd'%proc.pid).iterdir()]
        if not stock:
            future = srv.call_async(SetBool.Request(data=True))
            pump(.12)
            assert future.done() and future.result().success
        pump(.5,0.)
        start = pump(3.1,.4)
        stop = clock()
        pub.publish(Twist())
        if not stock:
            future = srv.call_async(SetBool.Request(data=False))
        pump(3.,0.)
        active = [t for t,f in events if f==LEFT]
        assert active and all(f in (ZERO,LEFT) for t,f in events if t>=start),set(f.hex() for t,f in events)
        zero = next(t for t,f in events if t>=stop and f==ZERO)
        assert active[-1]<zero and all(f==ZERO for t,f in events if t>=zero)
        return dict(stock=stock,start_ms=1000*(active[0]-start),stop_ms=1000*(zero-stop),
                    count=len(active),cmd=LEFT.hex(),zero=ZERO.hex(),tail=sum(t>=zero for t,f in events))
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        node.destroy_node()
        os.close(slave)
        os.close(fd)


if __name__=='__main__':
    assert os.environ['ROS_LOCALHOST_ONLY']=='1' and os.environ['ROS_DOMAIN_ID']=='93'
    rclpy.init(args=[])
    try:
        for stock in (True,False):
            print(json.dumps(trial(stock)),flush=True)
    finally:
        rclpy.shutdown()
