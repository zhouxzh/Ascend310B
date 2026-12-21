"""Read-only ROS sensor bridge for a stationary R550; no velocity interface."""
import argparse
from array import array
import base64
from bisect import bisect_left
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from multiprocessing.connection import Client
from pathlib import Path
import queue
import struct
import sys
import threading
import time

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.qos import qos_profile_sensor_data, QoSProfile, ReliabilityPolicy
from rclpy.serialization import deserialize_message
from rclpy.time import Time
from geometry_msgs.msg import Point, Transform
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, LaserScan, PointCloud2, PointField
from std_msgs.msg import Header, UInt8MultiArray
from visualization_msgs.msg import Marker, MarkerArray
from tf2_ros import Buffer, TransformListener
from surface_geometry import project_surface, merge_surface, box_edges
from semantic_navigation import person_nearby, speed_limit
from resource_sample import cpu_ticks
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'rviz'))
from mesh_protocol import encode_frame, encode_observation

COLORS = np.random.default_rng(12).integers(45, 235, (38, 3), dtype=np.uint8)
COLORS[0] = (0, 0, 0)
COLORS[1] = (172, 181, 194)
COLORS[2] = (76, 116, 128)


def mesh_message(packet):
    return UInt8MultiArray(data=array('B', packet))


class BufferedImage:
    """Keep serialized images until a synchronized frame is actually needed."""

    def __init__(self, payload):
        self.payload = payload
        self.decoded = None
        # Humble's plain CDR Image starts with the encapsulation and Header.stamp.
        # Use the ordinary ROS decoder for any other representation.
        if len(payload) >= 12 and payload[:2] in (b'\x00\x00', b'\x00\x01'):
            endian = '<' if payload[1] == 1 else '>'
            seconds, nanoseconds = struct.unpack_from(endian + 'iI', payload, 4)
            if nanoseconds < 1_000_000_000:
                self.timestamp = seconds + nanoseconds / 1e9
                return
        self.timestamp = stamp(self.message())

    def message(self):
        payload = self.payload
        decoded = self.decoded
        if decoded is None:
            decoded = deserialize_message(payload, Image)
            self.decoded = decoded
            self.payload = None
        return decoded


def stamp(msg):
    if isinstance(msg, BufferedImage):
        return msg.timestamp
    return msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9


def image_array(msg):
    # ROS owns the buffer. The NumPy view retains it until encoding finishes.
    data = memoryview(msg.data)
    if msg.encoding in ("rgb8", "bgr8"):
        image = np.ndarray((msg.height, msg.width, 3), dtype=np.uint8, buffer=data, strides=(msg.step, 3, 1))
        return image[:, :, ::-1].copy() if msg.encoding == "bgr8" else image
    if msg.encoding in ("16UC1", "mono16"):
        dtype = np.dtype(">u2" if msg.is_bigendian else "<u2")
        return np.ndarray((msg.height, msg.width), dtype=dtype, buffer=data, strides=(msg.step, 2)).astype(np.uint16, copy=False)
    if msg.encoding == "32FC1":
        dtype = np.dtype(">f4" if msg.is_bigendian else "<f4")
        meters = np.ndarray((msg.height, msg.width), dtype=dtype, buffer=data, strides=(msg.step, 4))
        return np.clip(np.nan_to_num(meters, nan=0., posinf=0., neginf=0.)*1000, 0, 65535).astype(np.uint16)
    raise ValueError(f"unsupported sensor encoding {msg.encoding}")


def rigid_transform(points, transform):
    q = transform.rotation
    x, y, z, w = q.x, q.y, q.z, q.w
    rotation = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                         [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                         [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    t = transform.translation
    return np.asarray(points) @ rotation.T + [t.x, t.y, t.z]


def point(xyz):
    return Point(x=float(xyz[0]), y=float(xyz[1]), z=float(xyz[2]))


def colored_cloud(xyz, rgb, header):
    rgb = np.asarray(rgb, dtype=np.uint32)
    fields = [PointField(name=name, offset=i*4, datatype=PointField.FLOAT32, count=1)
              for i, name in enumerate(('x', 'y', 'z'))]
    fields.append(PointField(name='rgb', offset=12, datatype=PointField.UINT32, count=1))
    data = np.empty(len(xyz), dtype=[('x','<f4'),('y','<f4'),('z','<f4'),('rgb','<u4')])
    data['x'], data['y'], data['z'] = xyz.T
    data['rgb'] = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
    return PointCloud2(header=header, height=1, width=len(data), fields=fields,
                       is_bigendian=False, point_step=16, row_step=16*len(data),
                       data=data.tobytes(), is_dense=True)


def run_worker(path, request, destination, mode):
    try:
        with Client(str(path), family="AF_UNIX") as client:
            client.send(request)
            if not client.poll(20.):
                raise TimeoutError(f"{mode} inference response timeout")
            result = client.recv()
            destination.put((mode, result, result.get('error')))
    except Exception as exc:
        destination.put((mode, None, str(exc)))


class Bridge(Node):
    def __init__(self, args):
        super().__init__("semantic_static_bridge")
        self.args = args
        self.navigation_risk = False
        self.navigation_stamp = 0.
        self.navigation_limit = None
        if args.semantic_navigation:
            from nav2_msgs.msg import SpeedLimit
            self.speed_limit_type = SpeedLimit
            self.speed_limit_pub = self.create_publisher(SpeedLimit, '/room/semantic_speed_limit', 1)
            self.navigation_metrics = (args.session / 'semantic_navigation.jsonl').open('a', buffering=1)
            self.create_timer(.5, self.publish_navigation_limit)
        if args.mesh_only:
            import cv2
            cv2.setNumThreads(1)
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.camera_mount = None
        self.camera_frame = None
        # Map TF may arrive after the camera frame during SLAM. Keep a short
        # bounded history so delayed transforms can still match capture time.
        # Geometry/model requests are much slower than the raw camera. Keep
        # timestamped samples over the same 6 s window, without retaining and
        # sorting every full-resolution image in the mobile bridge.
        mobile_mesh = args.mobile and args.no_http
        self.color_history_period = .12 if mobile_mesh else 0.
        self.depth_history_period = .07 if mobile_mesh else 0.
        self.adaptive = mobile_mesh and not args.mesh_only
        # At 3 Hz RGB and 6 Hz depth, two seconds cover delayed map TF.
        self.colors = deque(maxlen=6 if self.adaptive else (55 if mobile_mesh else 48))
        self.depths = deque(maxlen=12 if self.adaptive else (90 if mobile_mesh else 48))
        self.scans = deque(maxlen=32)
        self.info = None
        self.last_scan_view = 0.
        self.last_scan_wall = 0.
        self.last = {"rgbd": 0., "radar": 0.}
        self.last_stamp = {"rgbd": 0., "radar": 0.}
        # One in-flight request per modality, including legacy dual-model runs.
        self.outbox = queue.Queue(maxsize=2 if args.rgbd_hz and args.radar_hz else 1)
        if self.adaptive:
            self.cores = os.sched_getaffinity(0)
            self.previous_cpu = cpu_ticks(self.cores)
            self.cpu_percent = None
            self.overloaded = False
            self.create_timer(1., self.sample_load)
        self.busy = set()
        self.capture_transforms = {}
        self.map_correction = None
        self.map_segments = 0
        self.map_palette = COLORS
        self.map_labels = ()
        self.turn = "radar"
        self.state = {"objects": [], "tracks": [], "points": [], "scan": [], "timing_ms": {}, "frames": {"rgbd": 0, "radar": 0},
                      "errors": {}, "status": "waiting for live sensor observations", "rgbd_rate_hz": args.rgbd_hz, "radar_rate_hz": args.radar_hz}
        self.state['model'] = args.model or 'emsanet + dr-spaam'
        self.state['mobile'] = args.mobile
        self.lock = threading.Lock()
        self.markers = self.create_publisher(MarkerArray, "/perception/semantic_markers", 2)
        self.people = self.create_publisher(MarkerArray, "/perception/person_markers", 2)
        self.cloud = self.create_publisher(PointCloud2, "/perception/semantic_points", 2)
        self.surface = self.create_publisher(PointCloud2, '/perception/measured_surface', 1)
        self.mesh_input = self.create_publisher(UInt8MultiArray, '/perception/mesh_rgbd', qos_profile_sensor_data)
        self.mesh_labels = self.create_publisher(UInt8MultiArray, '/perception/mesh_observation', qos_profile_sensor_data)
        self.mesh_completion = self.create_publisher(UInt8MultiArray, '/perception/mesh_completion_rgbd', qos_profile_sensor_data)
        self.surface_points = np.empty((0, 3), dtype=np.float32)
        self.surface_colors = np.empty((0, 3), dtype=np.uint8)
        self.surface_stamp = self.surface_wall = 0.
        self.mesh_frames = 0
        self.color_received = self.depth_received = 0
        self.mesh_metrics = (args.session / 'mesh_capture.jsonl').open('a', buffering=1, encoding='utf-8')
        self.mesh_health = (args.session / 'mesh_health.jsonl').open('a', buffering=1, encoding='utf-8')
        self.last_health = 0.
        self.last_pose_stamp = 0.
        self.surface_correction = None
        self.surface_segments = 0
        self.preview = self.create_publisher(CompressedImage, '/perception/model_preview/compressed', 2)
        self.live_rgb = self.create_publisher(CompressedImage, '/camera/live/color/image_raw/compressed', qos_profile_sensor_data) if args.mesh_only or (args.mobile and args.no_http) else None
        self.last_preview_stamp = 0.
        self.completed = self.create_publisher(Image, '/perception/depth_completed', 2)
        self.completion_mask = self.create_publisher(Image, '/perception/depth_completion_mask', 2)
        self.camera_group = MutuallyExclusiveCallbackGroup()
        color_qos = QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE) if args.mesh_only and args.mobile else qos_profile_sensor_data
        if args.color_topic != '/camera/color/image_raw':
            color_qos = QoSProfile(depth=1,reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Image, args.color_topic, self.on_color, color_qos,
                                 callback_group=self.camera_group, raw=mobile_mesh)
        self.create_subscription(Image, args.depth_topic, self.on_depth, qos_profile_sensor_data,
                                 callback_group=self.camera_group, raw=mobile_mesh)
        self.create_subscription(CameraInfo, "/camera/color/camera_info", self.on_info, qos_profile_sensor_data,
                                 callback_group=self.camera_group)
        if args.radar_hz > 0 or (not args.mesh_only and not args.no_http):
            self.create_subscription(LaserScan, "/scan", self.on_scan, qos_profile_sensor_data)
        self.create_timer(.1 if args.mesh_only or args.no_http else .05, self.tick)
        if self.live_rgb is not None:
            self.create_timer(2. if args.mesh_only else 1.,self.publish_live_rgb,
                              callback_group=self.camera_group)
        self.metrics = (args.session / "inference.jsonl").open("a", buffering=1, encoding="utf-8")
        self.static_objects = []
        self.voxels = {}
        self.next_object = 1

    def sample_load(self):
        # Monitor the CPUs shared with Nav2, excluding the reserved I/O core.
        total, idle = cpu_ticks(self.cores)
        previous_total, previous_idle = self.previous_cpu
        self.previous_cpu = total, idle
        if total > previous_total:
            self.cpu_percent = 100 * (1 - (idle - previous_idle) / (total - previous_total))
            self.overloaded = self.cpu_percent >= (70 if self.overloaded else 80)

    def on_color(self, msg):
        self.color_received += 1
        if isinstance(msg, bytes):
            msg = BufferedImage(msg)
        if not self.colors or stamp(msg)-stamp(self.colors[-1]) >= self.color_history_period:
            self.colors.append(msg)

    def on_depth(self, msg):
        self.depth_received += 1
        if isinstance(msg, bytes):
            msg = BufferedImage(msg)
        if not self.depths or stamp(msg)-stamp(self.depths[-1]) >= self.depth_history_period:
            self.depths.append(msg)

    def publish_live_rgb(self):
        if not self.colors or not self.live_rgb.get_subscription_count():
            return
        msg = self.colors[-1]
        image_stamp = stamp(msg)
        if image_stamp <= self.last_preview_stamp or self.get_clock().now().nanoseconds/1e9-image_stamp > 4.:
            return
        try:
            import cv2
            if isinstance(msg, BufferedImage):
                msg = msg.message()
            image = cv2.resize(image_array(msg),(320,240),interpolation=cv2.INTER_AREA)
            ok, payload = cv2.imencode('.jpg',cv2.cvtColor(image,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,70])
            if ok:
                self.live_rgb.publish(CompressedImage(header=msg.header,format='jpeg',data=payload.tobytes()))
                self.last_preview_stamp = image_stamp
        except Exception as exc:
            self.set_error('rgb_preview',str(exc))

    def on_info(self, msg):
        self.info = msg

    def on_scan(self, msg):
        self.scans.append(msg)

    def transform(self, frame, time_s):
        if self.camera_mount is not None and frame == self.camera_frame:
            base = self.buffer.lookup_transform('map','base_footprint',Time(nanoseconds=int(time_s*1e9))).transform
            mount = self.camera_mount
            position = rigid_transform([[mount.translation.x,mount.translation.y,mount.translation.z]],base)[0]
            a,b = base.rotation,mount.rotation
            result = Transform()
            result.translation.x,result.translation.y,result.translation.z = map(float,position)
            result.rotation.x = a.w*b.x+a.x*b.w+a.y*b.z-a.z*b.y
            result.rotation.y = a.w*b.y-a.x*b.z+a.y*b.w+a.z*b.x
            result.rotation.z = a.w*b.z+a.x*b.y-a.y*b.x+a.z*b.w
            result.rotation.w = a.w*b.w-a.x*b.x-a.y*b.y-a.z*b.z
            return result
        return self.buffer.lookup_transform("map", frame, Time(nanoseconds=int(time_s*1e9))).transform

    def has_transform(self, frame, time_s):
        source = 'base_footprint' if self.camera_mount is not None and frame == self.camera_frame else frame
        return self.buffer.can_transform('map', source, Time(nanoseconds=int(time_s*1e9)))

    def available_scan(self, after):
        now_ros = self.get_clock().now().nanoseconds / 1e9
        return next((msg for msg in reversed(self.scans)
                     if after < stamp(msg) <= now_ros and now_ros-stamp(msg) < 2.
                     and self.has_transform(msg.header.frame_id, stamp(msg))), None)

    def ready_rgbd(self, after=None):
        colors, depth_history, info = list(self.colors), list(self.depths), self.info
        if not colors or not depth_history or info is None:
            return None
        now_ros = self.get_clock().now().nanoseconds / 1e9
        after = self.last_stamp['rgbd'] if after is None else after
        age_limit = 6. if self.args.mobile and self.args.mesh_only and self.args.no_http else 2.
        frame = info.header.frame_id
        if self.args.mobile and self.args.no_http and self.camera_mount is None:
            self.camera_mount = self.buffer.lookup_transform('base_footprint',frame,Time()).transform
            self.camera_frame = frame
        source = 'base_footprint' if self.camera_mount is not None and frame == self.camera_frame else frame
        latest = self.buffer.lookup_transform('map',source,Time())
        pose_stamp = stamp(latest) or now_ros
        self.last_pose_stamp = pose_stamp
        cutoff = min(now_ros-.10,pose_stamp)
        depths = depth_history  # callbacks retain monotonically ordered samples
        depth_times = [stamp(msg) for msg in depths]
        color = None
        depth = None
        for candidate in reversed(colors):
            time_s = stamp(candidate)
            if not after < time_s <= cutoff or now_ros-time_s >= age_limit:
                continue
            index = bisect_left(depth_times,time_s)
            candidates = range(max(0,index-1),min(len(depths),index+1))
            matched = depths[min(candidates,key=lambda i:abs(depth_times[i]-time_s))]
            if abs(stamp(matched)-time_s) <= .12 and self.has_transform(frame,time_s):
                color,depth = candidate,matched
                break
        if color is None:
            return None
        if isinstance(color, BufferedImage):
            color = color.message()
        if isinstance(depth, BufferedImage):
            depth = depth.message()
        if (color.width, color.height) != (depth.width, depth.height) or (color.width, color.height) != (info.width, info.height):
            self.set_error("rgbd", "registered color, depth and CameraInfo dimensions differ")
            return None
        # The aligned depth stream shares color pixels. Accept only the optical
        # color frame, or the driver's documented aligned depth frame.
        if color.header.frame_id != info.header.frame_id:
            self.set_error("rgbd", "color image and intrinsics frame mismatch")
            return None
        xyz_frame = info.header.frame_id
        transform = self.transform(xyz_frame, stamp(color))
        rotation = rigid_transform(np.eye(3), transform) - rigid_transform([[0,0,0]], transform)
        request = {"rgb": image_array(color), "depth": image_array(depth),
                "intrinsics": [info.k[0], info.k[4], info.k[2], info.k[5]], "stamp": stamp(color), "frame": xyz_frame,
                'rotation': rotation.T, 'mobile': self.args.mobile, 'tile_index': self.state['frames']['rgbd'],
                'map_only': self.args.no_http and (self.args.mesh_only or self.args.model == 'esanet'),
                'sync_ms':abs(stamp(color)-stamp(depth))*1000}
        return request, transform

    def update_surface(self):
        if self.args.mesh_only and not self.mesh_input.get_subscription_count():
            return
        capture = self.ready_rgbd(self.surface_stamp)
        if capture is None:
            return
        request, transform = capture
        if (self.args.accumulate_surface or self.args.mesh_only and self.args.mobile) and self.has_transform('odom_combined', request['stamp']):
            correction = self.transform('odom_combined', request['stamp'])
            t, q = correction.translation, correction.rotation
            state = np.array([t.x, t.y, 2*np.arctan2(q.z, q.w)])
            if self.surface_correction is not None:
                delta = state - self.surface_correction
                if np.linalg.norm(delta[:2]) > .20 or abs(np.arctan2(np.sin(delta[2]), np.cos(delta[2]))) > .15:
                    self.save_surface(f'measured_surface_segment_{self.surface_segments}')
                    self.surface_segments += 1
                    self.surface_points = self.surface_points[:0]
                    self.surface_colors = self.surface_colors[:0]
            self.surface_correction = state
        resolution = .02 if self.args.accumulate_surface else .01
        if not self.args.mesh_only:
            # Legacy surface display and accumulation are optional when the
            # desktop reconstructs the same measured depth independently.
            xyz, rgb = project_surface(request['depth'], request['rgb'], request['intrinsics'],
                                       stride=2 if self.args.accumulate_surface else 1)
            xyz = rigid_transform(xyz, transform)
            if not self.args.accumulate_surface:
                self.surface_points = self.surface_points[:0]
                self.surface_colors = self.surface_colors[:0]
            self.surface_points, self.surface_colors = merge_surface(
                xyz, rgb, self.surface_points, self.surface_colors, resolution=resolution)
            self.surface.publish(colored_cloud(self.surface_points, self.surface_colors,
                                 Header(frame_id='map', stamp=self.get_clock().now().to_msg())))
        self.surface_stamp = request['stamp']
        if self.mesh_input.get_subscription_count():
            camera_to_map = np.eye(4)
            camera_to_map[:3,:3] = request['rotation']
            t = transform.translation
            camera_to_map[:3,3] = [t.x,t.y,t.z]
            packet = encode_frame(
                request['rgb'], request['depth'], request['intrinsics'], camera_to_map,
                request['stamp'], self.surface_segments, self.args.model or '', jpeg_color=self.args.mesh_only)
            self.mesh_input.publish(mesh_message(packet))
            self.mesh_frames += 1
            depth = request['depth']
            self.mesh_metrics.write(json.dumps({'frame': self.mesh_frames, 'stamp': request['stamp'],
                'published_at': self.get_clock().now().nanoseconds/1e9, 'width': request['depth'].shape[1],
                'height': request['depth'].shape[0], 'segment': self.surface_segments, 'packet_bytes':len(packet),
                'sync_ms':request['sync_ms'],
                'valid_04_2m':int(np.count_nonzero((depth>=400)&(depth<=2000))),
                'valid_2_4m':int(np.count_nonzero((depth>2000)&(depth<=4000)))})+'\n')
        with self.lock:
            self.state['mesh_frames'] = self.mesh_frames
            self.state['measured_surface_points'] = len(self.surface_points)
            self.state['measured_surface_resolution_m'] = resolution
            self.state['measured_surface_segments'] = self.surface_segments
            self.state['errors'].pop('surface', None)

    def save_surface(self, stem='measured_surface'):
        if not len(self.surface_points):
            return
        records = np.empty(len(self.surface_points), dtype=[('x','<f4'),('y','<f4'),('z','<f4'),('r','u1'),('g','u1'),('b','u1')])
        records['x'], records['y'], records['z'] = self.surface_points.T
        records['r'], records['g'], records['b'] = self.surface_colors.T
        header = (f'ply\nformat binary_little_endian 1.0\nelement vertex {len(records)}\n'
                  'property float x\nproperty float y\nproperty float z\n'
                  'property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
        (self.args.session / f'{stem}.ply').write_bytes(header.encode() + records.tobytes())

    def ready_radar(self):
        scan = self.available_scan(self.last_stamp['radar'])
        if scan is None:
            return None
        self.transform(scan.header.frame_id, stamp(scan))
        return {"ranges": list(scan.ranges), "angle_min": scan.angle_min, "angle_increment": scan.angle_increment,
                "stamp": stamp(scan), "frame": scan.header.frame_id, 'mobile': self.args.mobile}

    def set_error(self, mode, error):
        with self.lock:
            self.state["errors"][mode] = error

    def marker(self, ns, ident, kind, xyz, scale, color):
        m = Marker()
        m.header.frame_id = "map"
        m.header.stamp = self.get_clock().now().to_msg()
        m.ns, m.id, m.type, m.action = ns, ident, kind, Marker.ADD
        m.pose.position = point(xyz)
        m.pose.orientation.w = 1.
        m.scale.x, m.scale.y, m.scale.z = map(float, scale)
        m.color.r, m.color.g, m.color.b, m.color.a = map(float, color)
        m.lifetime.sec = 4
        return m

    def accumulated_points(self):
        xyz = np.asarray([[(k[0]+.5)*.05,(k[1]+.5)*.05,(k[2]+.5)*.05] for k in self.voxels], dtype=np.float32).reshape(-1,3)
        classes = np.asarray([max(votes,key=votes.get) for votes in self.voxels.values()], dtype=np.uint8)
        return xyz, classes

    def save_semantic_map(self, stem='semantic_map'):
        if not self.args.accumulate_semantic or not self.voxels:
            return
        xyz, classes = self.accumulated_points()
        rgb = self.map_palette[classes]
        records = np.empty(len(xyz), dtype=[('x','<f4'),('y','<f4'),('z','<f4'),('r','u1'),('g','u1'),('b','u1'),('class','u1')])
        records['x'], records['y'], records['z'] = xyz.T
        records['r'], records['g'], records['b'] = rgb.T
        records['class'] = classes
        header = (f'ply\nformat binary_little_endian 1.0\nelement vertex {len(xyz)}\n'
                  'property float x\nproperty float y\nproperty float z\nproperty uchar red\n'
                  'property uchar green\nproperty uchar blue\nproperty uchar class_id\nend_header\n')
        (self.args.session / f'{stem}.ply').write_bytes(header.encode()+records.tobytes())
        (self.args.session / f'{stem}.json').write_text(json.dumps({'model': self.args.model,
            'voxels':len(xyz),'voxel_resolution_m':.05,'map_resets':self.map_segments,
            'labels':list(self.map_labels),'class_counts':np.bincount(classes).tolist()}, indent=2), encoding='utf-8')

    def check_map_correction(self, correction):
        if correction is None:
            return
        t, q = correction.translation, correction.rotation
        state = np.array([t.x,t.y,2*np.arctan2(q.z,q.w)])
        if self.map_correction is not None:
            delta = state-self.map_correction
            yaw = np.arctan2(np.sin(delta[2]),np.cos(delta[2]))
            if np.linalg.norm(delta[:2]) > .20 or abs(yaw) > .15:
                self.save_semantic_map(f'semantic_segment_{self.map_segments}')
                self.map_segments += 1
                self.voxels.clear()
                self.static_objects.clear()
        self.map_correction = state

    def publish_rgbd(self, result, transform, mesh_segment):
        cloud = rigid_transform(result["points"], transform)
        classes = result["classes"]
        palette = result.get('palette', COLORS)
        if mesh_segment == self.surface_segments and self.mesh_labels.get_subscription_count():
            instances = result.get('instances', np.zeros(len(cloud), dtype=np.uint32))
            mesh_cloud, mesh_classes = cloud, classes
            if 'dynamic_points' in result:
                dynamic = rigid_transform(result['dynamic_points'], transform)
                mesh_cloud = np.concatenate((cloud, dynamic))
                mesh_classes = np.concatenate((classes, np.full(len(dynamic), 31, dtype=np.uint8)))
                instances = np.concatenate((instances, np.zeros(len(dynamic), dtype=np.uint32)))
            self.mesh_labels.publish(mesh_message(encode_observation(
                result['model'], result['stamp'], mesh_segment, mesh_cloud, mesh_classes,
                instances, palette, result.get('labels', ()))))
        if (mesh_segment == self.surface_segments and 'completed_depth' in result
                and self.mesh_completion.get_subscription_count()):
            predicted = np.where(result['completion_mask'] > 0, result['completed_depth'], 0).astype(np.uint16)
            camera_to_map = np.eye(4)
            camera_to_map[:3,:3] = (rigid_transform(np.eye(3), transform)-rigid_transform([[0,0,0]], transform)).T
            t = transform.translation
            camera_to_map[:3,3] = [t.x,t.y,t.z]
            rgb = np.broadcast_to(np.array([255,205,48], dtype=np.uint8), (*predicted.shape,3))
            self.mesh_completion.publish(mesh_message(encode_frame(
                rgb,predicted,result['intrinsics'],camera_to_map,result['stamp'],mesh_segment,result['model'])))
        if self.args.mesh_only:
            # The desktop already associates the semantic observations with
            # its TSDF surface. Do not accumulate a second semantic map here.
            preview = CompressedImage(header=Header(frame_id=result['frame'],
                stamp=Time(nanoseconds=int(result['stamp']*1e9)).to_msg()), format='jpeg', data=result['jpeg'])
            self.preview.publish(preview)
            if self.args.no_http:
                return
            observed = []
            for obj in result['objects']:
                corners = rigid_transform(box_edges(obj['low'], obj['high']), transform)
                low, high = corners.min(0), corners.max(0)
                observed.append({**obj, 'id':obj['instance'], 'center':((low+high)/2).tolist(),
                    'size':np.maximum(high-low,.03).tolist(), 'color':palette[obj['class_id']].tolist(),
                    'last_seen':result['stamp']})
            with self.lock:
                self.state['points'] = np.column_stack((cloud, classes))[::4].round(3).tolist()
                self.state['objects'] = observed
                self.state['voxels'] = 0
                self.state['accumulated'] = False
            return
        current_frame_only = not self.args.accumulate_semantic and (self.args.mobile or result.get('model') in ('dfnet', 'fdct', 'pointnet', 'pointnet2'))
        self.map_palette = palette
        self.map_labels = result.get('labels',())
        if current_frame_only:
            self.voxels.clear()
            self.static_objects.clear()
        # One vote per observed 5 cm voxel per frame; map is local to this
        # stationary session and excludes pixels classified as people.
        frame_votes = {}
        for xyz, cls in zip(cloud, classes) if not current_frame_only else []:
            key = tuple(np.floor(xyz/.05).astype(int))
            votes = frame_votes.setdefault(key, {})
            votes[int(cls)] = votes.get(int(cls), 0)+1
        for key, votes in frame_votes.items():
            cls = max(votes, key=votes.get)
            if key not in self.voxels and len(self.voxels) >= 50000:
                continue
            counts = self.voxels.setdefault(key, {})
            counts[cls] = counts.get(cls, 0)+1
        mapped, mapped_classes = (cloud, classes) if current_frame_only else self.accumulated_points()
        self.cloud.publish(colored_cloud(mapped, palette[mapped_classes],
                           Header(frame_id='map', stamp=self.get_clock().now().to_msg())))
        array = MarkerArray()
        delete = Marker(action=Marker.DELETEALL)
        delete.header.frame_id = "map"
        array.markers.append(delete)
        if self.args.accumulate_semantic and len(cloud):
            center = np.median(cloud,axis=0)
            center[2] = max(.4,center[2]+.4)
            age = self.get_clock().now().nanoseconds/1e9-result['stamp']
            age_label = self.marker('map_status',0,Marker.TEXT_VIEW_FACING,center,[0,0,.16],[1,1,1,1])
            age_label.text = f"{result.get('model','semantic')} | {len(mapped)} voxels | {age:.1f}s"
            age_label.lifetime.sec = 12
            array.markers.append(age_label)
        observed = []
        for obj in result["objects"]:
            corners = np.array([[x,y,z] for x in [obj["low"][0],obj["high"][0]]
                                for y in [obj["low"][1],obj["high"][1]] for z in [obj["low"][2],obj["high"][2]]])
            corners = rigid_transform(corners, transform)
            low, high = corners.min(0), corners.max(0)
            center = (low+high)/2
            size = np.maximum(high-low,.03)
            matches = [(np.linalg.norm(center-np.asarray(item["center"])), item)
                       for item in self.static_objects if item["class_id"] == obj["class_id"] and item["id"] not in [x["id"] for x in observed]]
            old = min(matches, key=lambda x:x[0]) if matches else None
            ident = old[1]["id"] if old and old[0] < .4 else self.next_object
            if ident == self.next_object:
                self.next_object += 1
            if old and old[0] < .4:
                center = .6*center + .4*np.asarray(old[1]["center"])
                size = .6*size + .4*np.asarray(old[1]["size"])
            observed.append({**obj, "id": ident, "center": center.tolist(), "size": size.tolist(), "color": COLORS[obj["class_id"]].tolist(), "last_seen": result["stamp"]})
            color = [*(COLORS[obj["class_id"]]/255).tolist(), .9]
            outline = self.marker('objects', ident, Marker.LINE_LIST, [0,0,0], [.015,0,0], color)
            outline.points = [point(p) for p in box_edges(center-size/2, center+size/2)]
            array.markers.append(outline)
            label = self.marker("object_labels", ident, Marker.TEXT_VIEW_FACING, center+[0,0,size[2]/2+.06], [0,0,.10], [1,1,1,1])
            label.text = f"{obj['label']} #{ident}"
            array.markers.append(label)
        # Class-only models do not provide object instances. Show one
        # aggregate class label at the observed point centroid so the
        # map remains legible without inventing instance bounding boxes.
        if result.get('model') in ('esanet', 'pointnet', 'pointnet2', 'dfnet', 'fdct', 'emsanet'):
            labels = result.get('labels', ())
            for cls in np.unique(mapped_classes):
                cls = int(cls)
                if cls >= len(labels) or labels[cls] in ('void', 'measured'):
                    continue
                if any(obj['class_id']==cls for obj in observed):
                    continue
                observed_points = mapped[mapped_classes == cls]
                if len(observed_points) < (1 if result.get('model') in ('dfnet', 'fdct') else 12):
                    continue
                center = np.median(observed_points, axis=0)
                center[2] = max(.25, center[2]+.08)
                label = self.marker('semantic_classes', cls, Marker.TEXT_VIEW_FACING, center,
                                    [0, 0, .14], [*map(float,palette[cls]/255.),1.])
                label.text = str(labels[cls])
                label.lifetime.sec = 6
                array.markers.append(label)
        recent = [obj for obj in self.static_objects if obj["id"] not in {item["id"] for item in observed} and result["stamp"]-obj.get("last_seen", 0) <= 5.]
        self.static_objects = observed + recent
        self.markers.publish(array)
        preview = CompressedImage()
        preview.header = Header(frame_id=result['frame'], stamp=Time(nanoseconds=int(result['stamp']*1e9)).to_msg())
        preview.format = 'jpeg'
        preview.data = result['jpeg']
        self.preview.publish(preview)
        if 'completed_depth' in result:
            depth = np.ascontiguousarray(result['completed_depth'], dtype='<u2')
            msg = Image(header=preview.header, height=depth.shape[0], width=depth.shape[1],
                        encoding='16UC1', is_bigendian=0, step=depth.shape[1]*2, data=depth.tobytes())
            self.completed.publish(msg)
            mask = np.ascontiguousarray(result['completion_mask'], dtype=np.uint8)
            self.completion_mask.publish(Image(header=preview.header, height=mask.shape[0], width=mask.shape[1],
                                              encoding='mono8', is_bigendian=0, step=mask.shape[1], data=mask.tobytes()))
        with self.lock:
            self.state["objects"] = observed
            if not self.args.no_http:
                self.state["points"] = np.column_stack((mapped, mapped_classes))[::2].round(3).tolist()
            self.state["voxels"] = len(mapped)
            self.state['accumulated'] = self.args.accumulate_semantic
            self.state['map_resets'] = self.map_segments
            if not self.args.no_http:
                self.state["image"] = base64.b64encode(result["jpeg"]).decode()
            self.state['palette'] = palette.tolist()
            self.state['labels'] = list(result.get('labels', []))
            self.state['model_metrics'] = {key: result[key] for key in ('semantic_pixels', 'scene_class', 'predicted_pixels', 'sampled_points', 'valid_points') if key in result}

    def publish_radar(self, result, transform, mesh_segment):
        array = MarkerArray()
        delete = Marker(action=Marker.DELETEALL)
        delete.header.frame_id = "map"
        array.markers.append(delete)
        output = []
        for track in result["tracks"]:
            pos = rigid_transform([[*track["position"],0]], transform)[0]
            history = rigid_transform(np.column_stack((track["history"],np.zeros(len(track["history"])))), transform)
            velocity = rigid_transform([[*track["velocity"],0]], transform)[0]-rigid_transform([[0,0,0]], transform)[0]
            color = [.95,.27,.35,.85] if track["confirmed"] else [.95,.76,.25,.65]
            center = pos.copy()
            # Match the upstream DROW/DR-SPAAM convention of a planar candidate ring.
            angles = np.linspace(0, 2*np.pi, 21)
            ring_xyz = np.column_stack((track['position'][0]+.4*np.cos(angles),
                                        track['position'][1]+.4*np.sin(angles), np.zeros(len(angles))))
            ring = self.marker('persons', track['id'], Marker.LINE_STRIP, [0,0,0], [.018,0,0], color)
            ring.points = [point(p) for p in rigid_transform(ring_xyz, transform)]
            array.markers.append(ring)
            path = self.marker("tracks", track["id"], Marker.LINE_STRIP, [0,0,0], [.035,0,0], color)
            path.points = [point(p) for p in history]
            array.markers.append(path)
            label = self.marker("person_labels", track["id"], Marker.TEXT_VIEW_FACING, center+[0,0,.12], [0,0,.075], color)
            label.text = (f"candidate {track['score']:.2f}" if self.args.mobile else
                          f"P{track['id']}  {np.linalg.norm(velocity):.2f} m/s")
            array.markers.append(label)
            output.append({**track, "position": pos.tolist(), "history": history.tolist(), "velocity": velocity.tolist()})
        self.people.publish(array)
        if mesh_segment == self.surface_segments and self.mesh_labels.get_subscription_count():
            centers = np.asarray([track['position'] for track in output if track['age'] == 0.], dtype=np.float32).reshape(-1,3)
            self.mesh_labels.publish(mesh_message(encode_observation(
                result['model'],result['stamp'],mesh_segment,centers,np.zeros(len(centers), dtype=np.uint8),
                np.zeros(len(centers), dtype=np.uint32),[[255,208,70]],['person candidate'])))
        with self.lock:
            self.state["tracks"] = output
            self.state["detected"] = result["detections"]
            self.state["scan_valid"] = result["scan_valid"]

    def publish_navigation_limit(self):
        now = self.get_clock().now()
        age = now.nanoseconds / 1e9 - self.navigation_stamp
        limit = speed_limit(self.navigation_risk, age)
        msg = self.speed_limit_type()
        msg.header.stamp = now.to_msg()
        msg.percentage = True
        msg.speed_limit = limit
        self.speed_limit_pub.publish(msg)
        if limit != self.navigation_limit:
            self.navigation_metrics.write(json.dumps({'stamp': now.nanoseconds/1e9,
                'source_stamp': self.navigation_stamp, 'limit_percent': limit})+'\n')
            self.navigation_limit = limit

    def tick(self):
        if not self.outbox.empty():
            mode, result, error = self.outbox.get()
            self.busy.discard(mode)
            captured = self.capture_transforms.pop(mode,None)
            if error:
                self.set_error(mode, error)
                self.metrics.write(json.dumps({'mode': mode, 'model': self.args.model, 'error': error})+'\n')
            else:
                try:
                    age = self.get_clock().now().nanoseconds/1e9-result['stamp']
                    limit = 12. if self.args.accumulate_semantic or self.args.mesh_only else 5.
                    if self.args.mobile and not 0 <= age <= limit:
                        raise ValueError(f'expired model result: {age:.3f}s')
                    transform = captured[0] if captured is not None else self.transform(result["frame"], result["stamp"])
                    if self.args.accumulate_semantic and mode == 'rgbd' and captured is not None:
                        self.check_map_correction(captured[1])
                    segment = captured[2] if captured is not None else self.surface_segments
                    (self.publish_rgbd if mode == "rgbd" else self.publish_radar)(result, transform, segment)
                    if self.args.semantic_navigation:
                        self.navigation_stamp = result['stamp']
                        self.navigation_risk = (segment == self.surface_segments and
                            person_nearby(result, self.get_clock().now().nanoseconds/1e9))
                    robot = None
                    if not self.args.no_http:
                        try:
                            robot = self.transform('base_footprint', result['stamp']).translation
                        except Exception:
                            pass
                    with self.lock:
                        if robot is not None:
                            self.state['robot'] = [robot.x,robot.y,robot.z]
                        self.state["frames"][mode] += 1
                        self.state["timing_ms"][mode] = [round(v,2) for v in result["timing_ms"]]
                        self.state["errors"].pop(mode, None)
                        self.state["status"] = "live perception"
                        self.state['display_age_s'] = round(age,2)
                    age = self.get_clock().now().nanoseconds/1e9-result['stamp']
                    self.metrics.write(json.dumps({"mode": mode, 'model': result.get('model'), "stamp": result["stamp"], "timing_ms": result["timing_ms"],
                                                  'published': True,
                                                  'age_ms': age*1000, 'published_at': self.get_clock().now().nanoseconds/1e9,
                                                  'points': len(result.get('points', [])), 'detections': result.get('detections'),
                                                  'map_voxels':len(self.voxels), 'map_resets':self.map_segments,
                                                  'class_counts': np.bincount(result['classes']).tolist() if 'classes' in result else [],
                                                  'person_candidates': [{'position': t['position'], 'score': t['score']} for t in result.get('tracks', []) if t['age'] == 0.],
                                                  "observations": result.get('object_count', len(result.get("objects", result.get("tracks",[])))),
                                                  **{k:result[k] for k in ('semantic_pixels','predicted_pixels','sampled_points','valid_points','scene_class') if k in result}})+"\n")
                except Exception as exc:
                    self.set_error(mode, str(exc))
                    self.metrics.write(json.dumps({'mode': mode, 'model': result.get('model'), 'stamp': result.get('stamp'),
                                                   'timing_ms': result.get('timing_ms'), 'published': False,
                                                   'age_ms': (self.get_clock().now().nanoseconds/1e9-result['stamp'])*1000,
                                                   'error': str(exc)})+'\n')
        now = time.monotonic()
        if self.args.surface_hz > 0 and now-self.surface_wall >= 1/self.args.surface_hz:
            self.surface_wall = now
            try:
                self.update_surface()
            except Exception as exc:
                self.set_error('surface', str(exc))
        if self.args.mesh_only and now-self.last_health >= 2.:
            self.last_health = now
            self.mesh_health.write(json.dumps({'at':self.get_clock().now().nanoseconds/1e9,
                'latest_color':stamp(self.colors[-1]) if self.colors else None,
                'latest_depth':stamp(self.depths[-1]) if self.depths else None,
                'color_received':self.color_received,'depth_received':self.depth_received,
                'latest_pose':self.last_pose_stamp,'mesh_frames':self.mesh_frames,
                'rgbd_error':self.state['errors'].get('rgbd'),'surface_error':self.state['errors'].get('surface')})+'\n')
        scan = self.available_scan(self.last_scan_view) if not self.args.no_http and now-self.last_scan_wall >= .2 else None
        if scan is not None:
            try:
                ranges = np.asarray(scan.ranges)[::3]
                angle = scan.angle_min+np.arange(len(scan.ranges))[::3]*scan.angle_increment
                valid = np.isfinite(ranges)&(ranges >= .15)&(ranges <= 6.)
                points = np.column_stack((ranges[valid]*np.cos(angle[valid]),ranges[valid]*np.sin(angle[valid]),np.zeros(valid.sum())))
                points = rigid_transform(points,self.transform(scan.header.frame_id,stamp(scan)))
                with self.lock:
                    self.state["scan"] = points.round(3).tolist()
                    self.state["errors"].pop("scan", None)
                self.last_scan_view = stamp(scan)
                self.last_scan_wall = now
            except Exception as exc:
                self.set_error("scan", str(exc))
        now = time.monotonic()
        for mode in (self.turn, "rgbd" if self.turn == "radar" else "radar"):
            hz = self.args.rgbd_hz if mode == "rgbd" else self.args.radar_hz
            if mode in self.busy or hz <= 0 or now-self.last[mode] < 1/hz:
                continue
            if self.adaptive:
                if self.cpu_percent is None:
                    continue
                if self.overloaded:
                    # Skip this sample before TF lookup or image copies. Retry
                    # with the newest pair, never replay a backlog.
                    self.last[mode] = now - 1/hz + min(2., 1/hz)
                    with (self.args.session / 'inference_drops.jsonl').open('a') as log:
                        print(json.dumps(dict(at=time.time(), mode=mode,
                                              cpu_percent=self.cpu_percent)), file=log)
                    continue
            try:
                capture = self.ready_rgbd() if mode == "rgbd" else self.ready_radar()
            except Exception as exc:
                self.set_error(mode, str(exc))
                continue
            if not capture:
                continue
            request, tf = capture if mode == 'rgbd' else (capture, None)
            if self.args.accumulate_semantic or self.args.surface_hz > 0:
                try:
                    if tf is None:
                        tf = self.transform(request['frame'],request['stamp'])
                    correction = self.transform('odom_combined',request['stamp']) if self.has_transform('odom_combined',request['stamp']) else None
                    self.capture_transforms[mode] = (tf,correction,self.surface_segments)
                except Exception as exc:
                    self.set_error(mode,str(exc))
                    continue
            self.last[mode] = now
            self.last_stamp[mode] = request["stamp"]
            self.busy.add(mode)
            self.turn = "rgbd" if mode == "radar" else "radar"
            socket_dir = self.args.socket_dir or self.args.session
            threading.Thread(target=run_worker, args=(socket_dir / f"{mode}.sock", request, self.outbox, mode), daemon=True).start()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument('--socket-dir', type=Path, help='short case-relative socket directory')
    parser.add_argument("--port", default=7866, type=int)
    parser.add_argument("--rgbd-hz", type=float, default=.5)
    parser.add_argument("--radar-hz", type=float, default=1.)
    parser.add_argument('--model')
    parser.add_argument('--mobile', action='store_true')
    parser.add_argument('--accumulate-semantic', action='store_true', help='accumulate 5 cm semantic voxels in map coordinates')
    parser.add_argument('--surface-hz', type=float, default=.5, help='measured color surface update rate')
    parser.add_argument('--color-topic', default='/camera/color/image_raw')
    parser.add_argument('--depth-topic', default='/camera/depth/image_raw')
    parser.add_argument('--accumulate-surface', action='store_true', help='accumulate measured 2 cm RGB-D surface samples')
    parser.add_argument('--mesh-only', action='store_true', help='transfer registered RGB-D without board point-cloud projection')
    parser.add_argument('--no-http', action='store_true')
    parser.add_argument('--semantic-navigation', action='store_true', help='publish a fresh person-based Nav2 speed advisory')
    args = parser.parse_args()
    rclpy.init()
    node = Bridge(args)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/snapshot":
                with node.lock:
                    body = json.dumps(node.state).encode("utf-8")
                content = "application/json"
            elif self.path == "/":
                body = Path(__file__).with_name("semantic_static.html").read_bytes()
                content = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_):
            pass

    server = None if args.no_http else ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    if server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        # Sensor callbacks only buffer data; NPU RPCs run in separate workers.
        # One executor keeps the low-rate bridge from competing with Nav2.
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.save_semantic_map()
        node.save_surface()
        if server:
            server.shutdown()
            server.server_close()
        node.metrics.close()
        node.mesh_metrics.close()
        node.mesh_health.close()
        if args.semantic_navigation:
            node.navigation_metrics.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
