"""Project measured Astra depth points to a partial planar scan."""
import math
import numpy as np


ANGLE_MIN = -math.radians(29.2)
ANGLE_MAX = math.radians(29.2)
BINS = 81
ANGLE_INCREMENT = (ANGLE_MAX - ANGLE_MIN) / (BINS - 1)
RANGE_MIN = .30
RANGE_MAX = 2.0
CAMERA_HEIGHT = .15


def project_points(points, *, visibility=False):
    """Optical XYZ -> horizontal ranges. Missing returns remain NaN.

    The driver visibility scan additionally accepts measured ground points;
    only the obstacle scan is consumed by the navigation costmaps.
    """
    points = np.asarray(points, dtype=np.float32).reshape(-1, 3)
    x, y, z = points.T
    height = CAMERA_HEIGHT - y
    angle = np.arctan2(-x, z)
    distance = np.hypot(x, z)
    usable = (np.isfinite(points).all(axis=1) & (z > 0)
              & (height >= (-.03 if visibility else .035)) & (height <= 1.0)
              & (distance >= RANGE_MIN) & (distance <= RANGE_MAX)
              & (angle >= ANGLE_MIN) & (angle <= ANGLE_MAX))
    indices = np.rint((angle[usable] - ANGLE_MIN) / ANGLE_INCREMENT).astype(int)
    ranges = np.full(BINS, np.inf, dtype=np.float32)
    np.minimum.at(ranges, indices, distance[usable])
    ranges[np.isinf(ranges)] = np.nan
    return ranges


def unpack_xyz(message):
    """Read PointCloud2 XYZ, including organized clouds with row padding."""
    offsets = {}
    for field in message.fields:
        if field.name in ('x', 'y', 'z') and field.datatype == 7 and field.count == 1:
            offsets[field.name] = field.offset
    if (len(offsets) != 3 or not message.width or not message.height
            or any(offset < 0 or offset + 4 > message.point_step for offset in offsets.values())
            or message.row_step < message.width * message.point_step
            or len(message.data) < message.row_step * message.height):
        raise ValueError('invalid XYZ cloud layout')
    fmt = '>f4' if message.is_bigendian else '<f4'
    dtype = np.dtype({'names': ('x','y','z'), 'formats': (fmt,fmt,fmt),
                      'offsets': [offsets[n] for n in ('x','y','z')],
                      'itemsize': message.point_step})
    view = np.ndarray((message.height,message.width),dtype=dtype,buffer=message.data,
                      strides=(message.row_step,message.point_step))
    return np.column_stack([view[n].ravel() for n in ('x','y','z')])


def main():
    import argparse
    import csv
    import time
    import rclpy
    from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan, PointCloud2

    parser = argparse.ArgumentParser()
    parser.add_argument('--optical-frame',default='camera_depth_optical_frame')
    parser.add_argument('--diagnostics')
    parser.add_argument('--input-topic',default='/room/depth_navigation')
    parser.add_argument('--hz',type=float,default=5.)
    args = parser.parse_args()
    if not 0. < args.hz <= 30.:
        parser.error('--hz must be within (0, 30]')
    diagnostics = open(args.diagnostics,'w',newline='',buffering=1) if args.diagnostics else None
    writer = csv.writer(diagnostics) if diagnostics else None
    if writer:
        writer.writerow(['stamp_sec','stamp_nanosec','obstacle_bins','visibility_bins'])
    rclpy.init(args=[])
    node = rclpy.create_node('depth_scan')
    publisher = node.create_publisher(LaserScan, '/scan', qos_profile_sensor_data)
    visibility_publisher = node.create_publisher(LaserScan, '/room/depth_visibility',
                                                 qos_profile_sensor_data)
    last_publish = 0.

    def cloud(message):
        nonlocal last_publish
        if message.header.frame_id != args.optical_frame:
            return
        now = time.monotonic()
        if now-last_publish < 1./args.hz:
            return
        try:
            points = unpack_xyz(message)
        except ValueError:
            return
        output = LaserScan()
        output.header.stamp = message.header.stamp
        output.header.frame_id = 'depth_scan'
        output.angle_min = ANGLE_MIN
        output.angle_max = ANGLE_MAX
        output.angle_increment = ANGLE_INCREMENT
        output.scan_time = 1./args.hz
        output.range_min = RANGE_MIN
        output.range_max = RANGE_MAX
        obstacles = project_points(points)
        visibility = project_points(points,visibility=True)
        output.ranges = obstacles.tolist()
        publisher.publish(output)
        output.ranges = visibility.tolist()
        visibility_publisher.publish(output)
        last_publish = now
        if writer:
            writer.writerow([message.header.stamp.sec,message.header.stamp.nanosec,
                             np.count_nonzero(np.isfinite(obstacles)),
                             np.count_nonzero(np.isfinite(visibility))])

    latest = QoSProfile(depth=1,reliability=ReliabilityPolicy.BEST_EFFORT)
    node.create_subscription(PointCloud2,args.input_topic,cloud,latest)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if diagnostics:
            diagnostics.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
