"""Offline A/B test for SLAM rotation updates. No driver or actuator topics."""
import hashlib
import json
import math
from pathlib import Path
import signal
import subprocess
import sys
import time
from scan_gate import ScanGate

import numpy as np
import rclpy
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import OccupancyGrid
from sensor_msgs.msg import LaserScan
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster


def replay(folder, output):
    cfg = Path(__file__).resolve().parent/'config/nav.yaml'
    data = json.loads((folder/'trace.json').read_text())
    scan = np.load(folder/'scan.npz')
    t = scan['times'][:,0]
    angles = scan['angles']
    keep = abs(angles)<=math.radians(78)
    imu = np.array(data['imu'])
    yaw = np.interp(t,imu[1:,0],np.cumsum(np.diff(imu[:,0])*(imu[1:,2]-data['bias'])))
    rclpy.init(args=[])
    node = rclpy.create_node('rotation_fixture')
    tf = TransformBroadcaster(node)
    fixed = StaticTransformBroadcaster(node)
    laser = TransformStamped()
    laser.header.frame_id = 'base_footprint'
    laser.child_frame_id = 'laser'
    laser.transform.rotation.w = 1.
    laser.transform.translation.x = .121
    fixed.sendTransform(laser)
    pub = node.create_publisher(LaserScan,'/nav_scan',10)
    gated = node.create_publisher(LaserScan,'/explore_scan',10)
    gate = ScanGate()
    procs = []
    results = {}
    try:
        for key,minimum in [('baseline',.10),('turns',0.)]:
            records = results[key] = []
            def receive(m, records=records):
                records.append([m.info.width,m.info.height,sum(x>=0 for x in m.data),
                                hashlib.sha256(m.data.tobytes()).hexdigest()[:12]])
            node.create_subscription(OccupancyGrid,'/'+key+'/map',receive,10)
            args = ['/opt/ros/humble/lib/slam_toolbox/async_slam_toolbox_node',
                    '--ros-args','--params-file',str(cfg),'-p','minimum_travel_distance:='+str(minimum),
                    '-p','map_frame:=map_'+key,'-r','map:=/'+key+'/map',
                    '-r','/map:=/'+key+'/map','-p','scan_topic:='+('/explore_scan' if key=='turns' else '/nav_scan')]
            with (output/(key+'.log')).open('x') as log:
                procs.append(subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT))
        def pump(duration):
            end = time.monotonic()+duration
            while time.monotonic()<end:
                rclpy.spin_once(node,timeout_sec=.003)
        pump(3.)
        for i,stamp in enumerate(t):
            if stamp>data['stop']+4:
                break
            rot = TransformStamped()
            rot.header.frame_id = 'odom_combined'
            rot.child_frame_id = 'base_footprint'
            rot.header.stamp = node.get_clock().now().to_msg()
            rot.transform.rotation.z = math.sin(yaw[i]/2)
            rot.transform.rotation.w = math.cos(yaw[i]/2)
            tf.sendTransform(rot)
            msg = LaserScan()
            msg.header.frame_id = 'laser'
            msg.header.stamp = rot.header.stamp
            msg.angle_min = float(angles[keep][0])
            msg.angle_max = float(angles[keep][-1])
            msg.angle_increment = float(angles[1]-angles[0])
            msg.range_min,msg.range_max = .2,20.
            msg.ranges = scan['ranges'][i,keep].astype(np.float32).tolist()
            pub.publish(msg)
            if gate.accept((0.,0.,yaw[i]),bool(results['turns']),time.monotonic()):
                gated.publish(msg)
            pump(.083)
        pump(1.5)
        (output/'records.json').write_text(json.dumps(results))
        for key,records in results.items():
            print(key,len(records),records[:1],records[-1:],len({r[-1] for r in records}))
            if not records:
                raise RuntimeError('missing '+key+' map')
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
        for proc in procs:
            print('SLAM exit',proc.wait(timeout=5))
        node.destroy_node()
        rclpy.shutdown()
        if any(proc.returncode for proc in procs):
            raise RuntimeError('abnormal SLAM exit')


if __name__=='__main__':
    replay(Path(sys.argv[1]),Path(sys.argv[2]))
