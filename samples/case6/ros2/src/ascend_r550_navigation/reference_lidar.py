"""Independent stationary LiDAR registration for depth navigation experiments.

The scanner runs in a separate ROS domain and exits before navigation starts.
It never participates in the control or localization graph.
"""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

import numpy as np

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[2]
LASER_OFFSET = np.array([.121,0.])


def capture(output):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan
    for device in ('/dev/wheeltec_controller','/dev/wheeltec_lidar'):
        if subprocess.run(['fuser',device],capture_output=True).returncode!=1:
            raise RuntimeError('device busy: '+device)
    atlas = CASE/'ros2/lidar_ws/install/lslidar_driver'
    if not atlas.is_dir():
        atlas = Path('/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/install/lslidar_driver')
    os.environ.update(ROS_DOMAIN_ID='93',ROS_LOCALHOST_ONLY='1',
                      RMW_IMPLEMENTATION='rmw_cyclonedds_cpp',
                      CYCLONEDDS_URI='file://'+str(HERE/'config/cyclonedds_room.xml'))
    output = Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.with_suffix('.lidar.log').open('w') as log:
        child = subprocess.Popen(['bash','-ec','source "$1/setup.bash"; shift; exec "$@"',
            'reference',str(atlas.parent),str(atlas/'lib/lslidar_driver/lslidar_driver_node'),
            '--ros-args','-r','__ns:=/x10','-r','__node:=lslidar_driver_node',
            '--params-file',str(HERE/'config/lidar_m10p_top.yaml')],stdout=log,stderr=log)
        rclpy.init(args=[])
        node = rclpy.create_node('reference_lidar')
        scans = []
        def receive(msg):
            ranges = np.asarray(msg.ranges,dtype=np.float32)
            valid = np.isfinite(ranges) & (ranges>.15) & (ranges<5.)
            if msg.header.frame_id!='laser' or np.count_nonzero(valid)<100:
                return
            angles = msg.angle_min+np.arange(len(ranges))*msg.angle_increment
            bins = np.mod(np.rint(angles*180/math.pi).astype(int),360)
            row = np.full(360,np.inf,dtype=np.float32)
            np.minimum.at(row,bins[valid],ranges[valid])
            row[np.isinf(row)] = np.nan
            scans.append(row)
        node.create_subscription(LaserScan,'/scan',receive,qos_profile_sensor_data)
        try:
            deadline = time.monotonic()+20.
            while len(scans)<12 and time.monotonic()<deadline and child.poll() is None:
                rclpy.spin_once(node,timeout_sec=.10)
            if len(scans)<12:
                raise RuntimeError('insufficient stationary reference scans')
            np.savez_compressed(output,scans=np.asarray(scans))
            print('reference scans',len(scans),str(output),flush=True)
        finally:
            node.destroy_node()
            rclpy.shutdown()
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(timeout=5.)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.wait(timeout=5.)


def points(scans):
    scans = np.asarray(scans,float)
    median = np.full(scans.shape[1],np.nan)
    for i in range(scans.shape[1]):
        finite = scans[np.isfinite(scans[:,i]),i]
        if len(finite)>=len(scans)//2:
            median[i] = np.median(finite)
    a = np.radians(np.arange(len(median)))
    good = np.isfinite(median) & (median>.15) & (median<5.)
    return np.column_stack((median[good]*np.cos(a[good]),median[good]*np.sin(a[good])))[::2]


def rotation(angle):
    c,s = math.cos(angle),math.sin(angle)
    return np.array([[c,-s],[s,c]])


def register(reference,moving):
    reference,moving = np.asarray(reference),np.asarray(moving)
    if min(len(reference),len(moving))<40:
        raise ValueError('insufficient comparable LiDAR points')
    candidates = []
    for angle in np.radians(np.arange(-180,180,10)):
        R,t = rotation(angle),np.zeros(2)
        for _ in range(18):
            transformed = moving@R.T+t
            squared = ((transformed[:,None,:]-reference[None,:,:])**2).sum(axis=2)
            indices = squared.argmin(axis=1)
            errors = np.sqrt(squared[np.arange(len(moving)),indices])
            good = errors <= min(.65,np.quantile(errors,.75))
            if np.count_nonzero(good)<25:
                break
            a,b = transformed[good],reference[indices[good]]
            ac,bc = a.mean(axis=0),b.mean(axis=0)
            u,_,vt = np.linalg.svd((a-ac).T@(b-bc))
            dR = vt.T@u.T
            if np.linalg.det(dR)<0:
                vt[-1]*=-1
                dR = vt.T@u.T
            dt = bc-dR@ac
            R,t = dR@R,dR@t+dt
            if np.linalg.norm(dt)<.0005 and abs(math.atan2(dR[1,0],dR[0,0]))<.0005:
                break
        transformed = moving@R.T+t
        squared = ((transformed[:,None,:]-reference[None,:,:])**2).sum(axis=2)
        distances = np.concatenate((np.sqrt(squared.min(axis=1)),np.sqrt(squared.min(axis=0))))
        inliers = distances<.18
        score = np.mean(np.minimum(distances,.35))
        candidates.append((score,R,t,float(inliers.mean()),
                           float(np.sqrt(np.mean(distances[inliers]**2))) if inliers.any() else None))
    score,R,t,overlap,rmse = min(candidates,key=lambda c:c[0])
    base = LASER_OFFSET+t-R@LASER_OFFSET
    return {'x_m':float(base[0]),'y_m':float(base[1]),
            'displacement_m':float(np.linalg.norm(base)),
            'yaw_degrees':math.degrees(math.atan2(R[1,0],R[0,0])),
            'matched_fraction':overlap,'inlier_rmse_m':rmse,'score_m':float(score)}


def rear_wall(samples, depth=3.):
    """Estimate the confirmed straight rear wall in the initial base frame."""
    samples = np.asarray(samples)+LASER_OFFSET
    rear = samples[(samples[:,0]<-.1)&(samples[:,0]>-1.2)&(np.abs(samples[:,1])<.65)]
    if len(rear)<8:
        raise ValueError('too few rear-wall returns')
    x, y = rear.T
    slope, intercept = 0., np.median(x)
    for _ in range(3):
        mask = np.abs(x-slope*y-intercept)<.09
        if mask.sum()<8 or np.ptp(y[mask])<.25:
            raise ValueError('rear-wall line is not sufficiently observed')
        slope,intercept = np.linalg.lstsq(np.column_stack((y[mask],np.ones(mask.sum()))),x[mask],rcond=None)[0]
    normal = np.array([1.,-slope])/math.sqrt(1+slope*slope)
    distance = -intercept*normal[0]
    if not 0 < distance < depth:
        raise ValueError('rear-wall distance is outside the requested strip')
    return {'rear_m':float(distance),'front_m':float(depth-distance),
            'yaw_degrees':math.degrees(math.atan2(normal[1],normal[0])),
            'inliers':int(mask.sum()),'rmse_m':float(np.sqrt(np.mean((x[mask]-slope*y[mask]-intercept)**2))*normal[0])}


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command',required=True)
    c = commands.add_parser('capture')
    c.add_argument('output')
    e = commands.add_parser('estimate')
    e.add_argument('start')
    e.add_argument('finish')
    w = commands.add_parser('wall')
    w.add_argument('scan')
    args = parser.parse_args()
    if args.command=='capture':
        capture(args.output)
    elif args.command=='wall':
        print(json.dumps(rear_wall(points(np.load(args.scan)['scans'])),indent=2))
    else:
        start = np.load(args.start)['scans']
        finish = np.load(args.finish)['scans']
        result = register(points(start),points(finish))
        result['stationary_repeatability'] = register(points(start[:6]),points(start[6:]))
        print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
