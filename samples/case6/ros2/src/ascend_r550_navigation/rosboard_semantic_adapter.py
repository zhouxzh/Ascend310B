"""Read-only ROSBoard adapter for combined semantic geometry and person tracks."""
import copy
import argparse
import json
import math
from pathlib import Path

import numpy as np
import cv2
import rclpy
from geometry_msgs.msg import Point
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image, PointCloud2
from sensor_msgs_py import point_cloud2
from std_msgs.msg import ColorRGBA
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker, MarkerArray
from rosboard_slam_overlay import load_map, rotation
from semantic_static_bridge import image_array


class SemanticAdapter(Node):
    def __init__(self, alignment=None, live_map=False):
        super().__init__("rosboard_semantic_adapter")
        self.cloud = None
        self.objects = []
        self.people = []
        self.objects_received = None
        self.people_received = None
        self.live_map = live_map
        self.map_background = None
        self.map_frame = 'map'
        self.grid_rotation = np.eye(2)
        self.slam = self.load_slam(alignment) if alignment else []
        if live_map:
            self.tf_buffer = Buffer()
            self.tf_listener = TransformListener(self.tf_buffer, self)
            qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                             durability=DurabilityPolicy.TRANSIENT_LOCAL)
            self.create_subscription(OccupancyGrid, '/perception/live_slam_grid', self.on_live_map, qos)
        self.publisher = self.create_publisher(MarkerArray, "/perception/rosboard_scene", 2)
        self.map_publisher = self.create_publisher(Image, "/perception/semantic_slam_map", 2)
        self.depth_publisher = self.create_publisher(PointCloud2, '/perception/depth_points', 2)
        self.depth_info = None
        self.last_depth = 0
        self.create_subscription(CameraInfo, '/camera/color/camera_info', self.on_depth_info, qos_profile_sensor_data)
        self.create_subscription(Image, '/camera/depth/image_raw', self.on_depth, qos_profile_sensor_data)
        self.create_subscription(PointCloud2, "/perception/semantic_points", self.on_cloud, qos_profile_sensor_data)
        self.create_subscription(MarkerArray, "/perception/semantic_markers", self.on_objects, 2)
        self.create_subscription(MarkerArray, "/perception/person_markers", self.on_people, 2)
        self.create_timer(0.7, self.publish_scene)

    def on_depth_info(self, message):
        self.depth_info = message

    def on_depth(self, message):
        now = self.get_clock().now().nanoseconds
        info = self.depth_info
        if not self.depth_publisher.get_subscription_count() or info is None or now-self.last_depth < 1_000_000_000:
            return
        if (message.width, message.height) != (info.width, info.height) or min(info.k[0], info.k[4]) <= 0:
            return
        self.last_depth = now
        depth = image_array(message)[::4,::4].astype(np.float32)*.001
        v,u = np.mgrid[0:message.height:4, 0:message.width:4]
        valid = (depth > .15) & (depth < 5.)
        z = depth[valid]
        # ROS camera-aligned display coordinates: x forward, y left, z up.
        xyz = np.column_stack((z, -(u[valid]-info.k[2])*z/info.k[0], -(v[valid]-info.k[5])*z/info.k[4])).astype(np.float32)
        header = copy.copy(message.header)
        header.frame_id = 'camera_link'
        self.depth_publisher.publish(point_cloud2.create_cloud_xyz32(header, xyz))

    @staticmethod
    def yaw(q):
        return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))

    def on_live_map(self, message):
        width, height = message.info.width, message.info.height
        if not width or not height or len(message.data) != width*height:
            return
        grid = np.asarray(message.data, dtype=np.int16).reshape(height, width)[::-1]
        pixels = np.where(grid < 0, 145, 255 - np.clip(grid, 0, 100)*255//100).astype(np.uint8)
        self.map_background = cv2.cvtColor(pixels, cv2.COLOR_GRAY2BGR)
        origin = message.info.origin
        self.map_origin = np.array([origin.position.x, origin.position.y])
        self.grid_rotation = rotation(self.yaw(origin.orientation))
        self.map_resolution = float(message.info.resolution)
        self.map_frame = message.header.frame_id
        if not hasattr(self, 'live_map_stamp'):
            self.get_logger().info(f'Received live SLAM grid {width}x{height}, {self.map_resolution:.3f} m, frame {self.map_frame}')
        self.live_map_stamp = message.header.stamp

    def load_slam(self, alignment):
        registration = json.loads(alignment.read_text())
        meta, grid = load_map(Path(registration['map']))
        origin = np.asarray(meta['origin'][:2])
        position = np.array([registration['x_m'], registration['y_m']])
        transform = rotation(registration['yaw_rad'])
        self.map_origin = origin
        self.map_position = position
        self.map_rotation = transform
        self.map_resolution = float(meta['resolution'])
        self.map_background = cv2.cvtColor(grid[::-1].copy(), cv2.COLOR_GRAY2BGR)
        unknown = (grid[::-1] > 255*(1-meta['occupied_thresh'])) & (grid[::-1] < 255*(1-meta['free_thresh']))
        self.map_background[unknown] = (145, 145, 145)
        stride = max(1, round(.075 / meta['resolution']))
        resolution = float(meta['resolution']) * stride
        # A compact run-length representation of observed floor and walls.
        grid = grid[::stride, ::stride]
        markers = []
        for index, (name, mask, rgba) in enumerate((
            ('slam_free', grid >= 255*(1-meta['free_thresh']), (.30,.40,.44,.48)),
            ('slam_occupied', grid <= 255*(1-meta['occupied_thresh']), (.72,.80,.81,.95)),
        )):
            marker = Marker()
            marker.header.frame_id = 'map'
            marker.ns, marker.id, marker.type = name, index, Marker.LINE_LIST
            marker.pose.orientation.w = 1.
            marker.scale.x = resolution
            marker.color = ColorRGBA(r=rgba[0], g=rgba[1], b=rgba[2], a=rgba[3])
            for y, row in enumerate(mask):
                transitions = np.flatnonzero(np.diff(np.r_[False, row, False]))
                for x0, x1 in transitions.reshape(-1, 2):
                    for x in (x0, x1):
                        q = (origin + np.array([x, y+.5])*resolution-position) @ transform
                        marker.points.append(Point(x=float(q[0]), y=float(q[1]), z=-.025))
            markers.append(marker)
        self.get_logger().info(f'Loaded saved SLAM map: {registration}')
        return markers

    def publish_map_image(self, array):
        if self.live_map:
            try:
                transform = self.tf_buffer.lookup_transform(self.map_frame, 'map', Time()).transform
            except TransformException:
                return
            self.map_position = np.array([transform.translation.x, transform.translation.y])
            self.map_rotation = rotation(self.yaw(transform.rotation))
        image = self.map_background.copy()
        # Keep the native ROSBoard image compressor below its 800 px resize threshold.
        scale = 780 / max(image.shape[:2])
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)

        def pixel(x, y):
            q = (np.array([x, y]) @ self.map_rotation.T + self.map_position-self.map_origin) @ self.grid_rotation / self.map_resolution
            return int(round(q[0]*scale)), int(round(image.shape[0]-1-q[1]*scale))

        def color(c):
            return tuple(int(round(255*v)) for v in (c.b, c.g, c.r))

        labels = []
        for marker in array.markers:
            p = marker.pose.position
            if marker.ns == 'semantic_cloud':
                for point, rgba in zip(marker.points, marker.colors):
                    cv2.circle(image, pixel(point.x, point.y), 2, color(rgba), -1)
            elif marker.ns == 'objects':
                corners = [pixel(p.x+x*marker.scale.x/2, p.y+y*marker.scale.y/2) for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]]
                cv2.polylines(image, [np.asarray(corners, dtype=np.int32)], True, color(marker.color), 2, cv2.LINE_AA)
            elif marker.ns == 'tracks' and len(marker.points) > 1:
                pts = [pixel(q.x, q.y) for q in marker.points]
                cv2.polylines(image, [np.asarray(pts, dtype=np.int32)], False, color(marker.color), 2, cv2.LINE_AA)
            elif marker.ns == 'persons':
                cv2.circle(image, pixel(p.x,p.y), 6, color(marker.color), 2, cv2.LINE_AA)
            elif marker.ns in ('object_labels', 'person_labels'):
                labels.append((pixel(p.x,p.y), marker.text, color(marker.color)))
        base = pixel(0,0)
        cv2.arrowedLine(image, base, pixel(.35,0), (255,80,20), 3, cv2.LINE_AA, tipLength=.35)
        cv2.circle(image, base, 5, (255,80,20), -1)
        cv2.putText(image, 'R550', (base[0]+6,base[1]+14), cv2.FONT_HERSHEY_SIMPLEX, .45, (255,80,20), 2, cv2.LINE_AA)
        # Place contrasting callouts with non-overlapping label boxes.
        height, width = image.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = max(.50, min(.78, max(height, width)/1000))
        occupied = [(0, 0, width, 30), (base[0]-8,base[1]-8,base[0]+55,base[1]+20)]
        for (x, y), label, col in labels:
            if not (0 <= x < width and 0 <= y < height):
                continue
            (tw, th), baseline = cv2.getTextSize(label, font, font_scale, 2)
            bw, bh = tw+12, th+baseline+10
            candidates = [(x+dx, y+dy) for distance in range(12, max(width,height), 22)
                          for dx,dy in [(distance,-bh-distance),(-bw-distance,-bh-distance),
                                        (distance,distance),(-bw-distance,distance),
                                        (distance,-bh//2),(-bw-distance,-bh//2),(-bw//2,-bh-distance),(-bw//2,distance)]]
            for lx, ly in candidates:
                box = (lx, ly, lx+bw, ly+bh)
                if lx<2 or ly<30 or box[2]>=width-2 or box[3]>=height-2:
                    continue
                if any(box[0]<b[2]+3 and box[2]>b[0]-3 and box[1]<b[3]+3 and box[3]>b[1]-3 for b in occupied):
                    continue
                occupied.append(box)
                cv2.line(image, (x,y), (max(lx,min(x,box[2])),max(ly,min(y,box[3]))), (50,50,50), 1, cv2.LINE_AA)
                cv2.rectangle(image, (lx,ly), (box[2],box[3]), (30,30,32), -1)
                cv2.rectangle(image, (lx,ly), (box[2],box[3]), col, 1)
                cv2.putText(image,label,(lx+6,ly+th+4),font,font_scale,(255,255,255),2,cv2.LINE_AA)
                break
        if self.live_map:
            cv2.rectangle(image, (0,0), (image.shape[1],30), (42,42,42), -1)
            cv2.putText(image, 'LIVE SLAM | semantic + tracks', (8,21), font, .6, (255,255,255), 1, cv2.LINE_AA)
        msg = Image()
        msg.header.frame_id = self.map_frame
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.height, msg.width = image.shape[:2]
        msg.encoding = 'bgr8'
        msg.step = msg.width * 3
        msg.data = image.tobytes()
        self.map_publisher.publish(msg)

    def on_cloud(self, message):
        if message.header.frame_id != "map":
            return
        points = point_cloud2.read_points(message, field_names=("x", "y", "z", "rgb"), skip_nans=True)
        # Bound the JSON payload; RViz retains the full-resolution point cloud.
        stride = max(1, int(np.ceil(len(points) / 3500)))
        points = points[::stride]
        marker = Marker()
        marker.header = message.header
        marker.ns, marker.id, marker.type, marker.action = "semantic_cloud", 0, Marker.POINTS, Marker.ADD
        marker.pose.orientation.w = 1.
        marker.scale.x = marker.scale.y = .05
        marker.color.a = 1.
        for p in points:
            marker.points.append(Point(x=float(p["x"]), y=float(p["y"]), z=float(p["z"])))
            rgb = int(p["rgb"])
            marker.colors.append(ColorRGBA(r=((rgb >> 16) & 255)/255., g=((rgb >> 8) & 255)/255., b=(rgb & 255)/255., a=1.))
        self.cloud = marker

    def on_objects(self, message):
        self.objects = [m for m in message.markers if m.action == Marker.ADD and m.header.frame_id == "map"]
        self.objects_received = self.get_clock().now()

    def on_people(self, message):
        self.people = [m for m in message.markers if m.action == Marker.ADD and m.header.frame_id == "map"]
        self.people_received = self.get_clock().now()

    def publish_scene(self):
        if self.cloud is None:
            return
        now = self.get_clock().now()
        # Rebuild a complete display snapshot; never persist an expired person.
        array = MarkerArray()
        array.markers.extend(self.slam)
        array.markers.append(self.cloud)
        for markers, received in ((self.objects, self.objects_received), (self.people, self.people_received)):
            if received is not None and (now-received).nanoseconds < 4_000_000_000:
                array.markers.extend(copy.copy(markers))
        self.publisher.publish(array)
        if self.map_background is not None and self.map_publisher.get_subscription_count():
            self.publish_map_image(array)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--alignment', type=Path)
    mode.add_argument('--live-map', action='store_true')
    args = parser.parse_args()
    rclpy.init(args=[])
    node = SemanticAdapter(args.alignment, args.live_map)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
