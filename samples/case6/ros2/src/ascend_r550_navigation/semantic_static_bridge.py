"""Read-only ROS sensor bridge for a stationary R550; no velocity interface."""
import argparse
import base64
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from multiprocessing.connection import Client
from pathlib import Path
import queue
import threading
import time

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from geometry_msgs.msg import Point
from sensor_msgs.msg import CameraInfo, Image, LaserScan, PointCloud2, PointField
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Header
from visualization_msgs.msg import Marker, MarkerArray
from tf2_ros import Buffer, TransformListener

COLORS = np.random.default_rng(12).integers(45, 235, (38, 3), dtype=np.uint8)
COLORS[0] = (0, 0, 0)
COLORS[1] = (172, 181, 194)
COLORS[2] = (76, 116, 128)


def stamp(msg):
    return msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9


def image_array(msg):
    if msg.encoding in ("rgb8", "bgr8"):
        array = np.ndarray((msg.height, msg.width, 3), dtype=np.uint8, buffer=bytes(msg.data), strides=(msg.step, 3, 1)).copy()
        return array[:, :, ::-1].copy() if msg.encoding == "bgr8" else array
    if msg.encoding in ("16UC1", "mono16"):
        dtype = np.dtype(">u2" if msg.is_bigendian else "<u2")
        return np.ndarray((msg.height, msg.width), dtype=dtype, buffer=bytes(msg.data), strides=(msg.step, 2)).astype(np.uint16)
    if msg.encoding == "32FC1":
        dtype = np.dtype(">f4" if msg.is_bigendian else "<f4")
        meters = np.ndarray((msg.height, msg.width), dtype=dtype, buffer=bytes(msg.data), strides=(msg.step, 4))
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


def run_worker(path, request, destination, mode):
    try:
        with Client(str(path), family="AF_UNIX") as client:
            client.send(request)
            if not client.poll(20.):
                raise TimeoutError(f"{mode} inference response timeout")
            destination.put((mode, client.recv(), None))
    except Exception as exc:
        destination.put((mode, None, str(exc)))


class Bridge(Node):
    def __init__(self, args):
        super().__init__("semantic_static_bridge")
        self.args = args
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.colors = deque(maxlen=12)
        self.depths = deque(maxlen=12)
        self.info = self.scan = None
        self.last = {"rgbd": 0., "radar": 0.}
        self.last_stamp = {"rgbd": 0., "radar": 0.}
        self.outbox = queue.Queue()
        self.busy = set()
        self.turn = "radar"
        self.state = {"objects": [], "tracks": [], "points": [], "scan": [], "timing_ms": {}, "frames": {"rgbd": 0, "radar": 0},
                      "errors": {}, "status": "waiting for live sensor observations", "rgbd_rate_hz": args.rgbd_hz, "radar_rate_hz": args.radar_hz}
        self.lock = threading.Lock()
        self.markers = self.create_publisher(MarkerArray, "/perception/semantic_markers", 2)
        self.people = self.create_publisher(MarkerArray, "/perception/person_markers", 2)
        self.cloud = self.create_publisher(PointCloud2, "/perception/semantic_points", 2)
        self.create_subscription(Image, "/camera/color/image_raw", self.on_color, qos_profile_sensor_data)
        self.create_subscription(Image, "/camera/depth/image_raw", self.on_depth, qos_profile_sensor_data)
        self.create_subscription(CameraInfo, "/camera/color/camera_info", self.on_info, qos_profile_sensor_data)
        self.create_subscription(LaserScan, "/scan", self.on_scan, qos_profile_sensor_data)
        self.create_timer(.05, self.tick)
        self.metrics = (args.session / "inference.jsonl").open("a", buffering=1, encoding="utf-8")
        self.static_objects = []
        self.voxels = {}
        self.next_object = 1

    def on_color(self, msg):
        self.colors.append(msg)

    def on_depth(self, msg):
        self.depths.append(msg)

    def on_info(self, msg):
        self.info = msg

    def on_scan(self, msg):
        self.scan = msg

    def transform(self, frame, time_s):
        return self.buffer.lookup_transform("map", frame, Time(nanoseconds=int(time_s*1e9))).transform

    def ready_rgbd(self):
        if not self.colors or not self.depths or self.info is None:
            return None
        now_ros = self.get_clock().now().nanoseconds / 1e9
        candidates = [msg for msg in self.colors if self.last_stamp["rgbd"] < stamp(msg) <= now_ros-.10]
        if not candidates:
            return None
        color, info = candidates[-1], self.info
        depth = min(self.depths, key=lambda msg: abs(stamp(msg)-stamp(color)))
        if abs(stamp(color)-stamp(depth)) > .12:
            return None
        if (color.width, color.height) != (depth.width, depth.height) or (color.width, color.height) != (info.width, info.height):
            self.set_error("rgbd", "registered color, depth and CameraInfo dimensions differ")
            return None
        # The aligned depth stream shares color pixels. Accept only the optical
        # color frame, or the driver's documented aligned depth frame.
        if color.header.frame_id != info.header.frame_id:
            self.set_error("rgbd", "color image and intrinsics frame mismatch")
            return None
        xyz_frame = info.header.frame_id
        self.transform(xyz_frame, stamp(color))
        return {"rgb": image_array(color), "depth": image_array(depth),
                "intrinsics": [info.k[0], info.k[4], info.k[2], info.k[5]], "stamp": stamp(color), "frame": xyz_frame}

    def ready_radar(self):
        scan = self.scan
        if scan is None or stamp(scan) <= self.last_stamp["radar"]:
            return None
        self.transform(scan.header.frame_id, stamp(scan))
        return {"ranges": list(scan.ranges), "angle_min": scan.angle_min, "angle_increment": scan.angle_increment,
                "stamp": stamp(scan), "frame": scan.header.frame_id}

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

    def publish_rgbd(self, result, transform):
        cloud = rigid_transform(result["points"], transform)
        classes = result["classes"]
        # One vote per observed 5 cm voxel per frame; map is local to this
        # stationary session and excludes pixels classified as people.
        frame_votes = {}
        for xyz, cls in zip(cloud, classes):
            key = tuple(np.floor(xyz/.05).astype(int))
            votes = frame_votes.setdefault(key, {})
            votes[int(cls)] = votes.get(int(cls), 0)+1
        for key, votes in frame_votes.items():
            cls = max(votes, key=votes.get)
            if key not in self.voxels and len(self.voxels) >= 50000:
                continue
            counts = self.voxels.setdefault(key, {})
            counts[cls] = counts.get(cls, 0)+1
        mapped = np.asarray([[(k[0]+.5)*.05,(k[1]+.5)*.05,(k[2]+.5)*.05] for k in self.voxels], dtype=np.float32).reshape(-1,3)
        mapped_classes = np.array([max(votes,key=votes.get) for votes in self.voxels.values()], dtype=np.uint8)
        rgb = COLORS[mapped_classes].astype(np.uint32)
        packed = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
        header = Header(frame_id="map", stamp=self.get_clock().now().to_msg())
        fields = [PointField(name=name, offset=i*4, datatype=PointField.FLOAT32, count=1)
                  for i, name in enumerate(("x","y","z"))]
        fields.append(PointField(name="rgb", offset=12, datatype=PointField.UINT32, count=1))
        self.cloud.publish(point_cloud2.create_cloud(header, fields, [(float(x),float(y),float(z),int(c)) for (x,y,z),c in zip(mapped,packed)]))
        array = MarkerArray()
        delete = Marker(action=Marker.DELETEALL)
        delete.header.frame_id = "map"
        array.markers.append(delete)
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
            color = [*(COLORS[obj["class_id"]]/255).tolist(), .42]
            array.markers.append(self.marker("objects", ident, Marker.CUBE, center, size, color))
            label = self.marker("object_labels", ident, Marker.TEXT_VIEW_FACING, center+[0,0,size[2]/2+.06], [0,0,.10], [1,1,1,1])
            label.text = f"{obj['label']} #{ident}"
            array.markers.append(label)
        recent = [obj for obj in self.static_objects if obj["id"] not in {item["id"] for item in observed} and result["stamp"]-obj.get("last_seen", 0) <= 5.]
        self.static_objects = observed + recent
        self.markers.publish(array)
        with self.lock:
            self.state["objects"] = observed
            self.state["points"] = np.column_stack((mapped, mapped_classes))[::2].round(3).tolist()
            self.state["voxels"] = len(mapped)
            self.state["image"] = base64.b64encode(result["jpeg"]).decode()

    def publish_radar(self, result, transform):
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
            center[2] = .8
            array.markers.append(self.marker("persons", track["id"], Marker.CYLINDER, center, [.35,.35,1.6], color))
            path = self.marker("tracks", track["id"], Marker.LINE_STRIP, [0,0,0], [.035,0,0], color)
            path.points = [point(p) for p in history]
            array.markers.append(path)
            label = self.marker("person_labels", track["id"], Marker.TEXT_VIEW_FACING, center+[0,0,.90], [0,0,.13], color)
            label.text = f"P{track['id']}  {np.linalg.norm(velocity):.2f} m/s"
            array.markers.append(label)
            output.append({**track, "position": pos.tolist(), "history": history.tolist(), "velocity": velocity.tolist()})
        self.people.publish(array)
        with self.lock:
            self.state["tracks"] = output
            self.state["detected"] = result["detections"]
            self.state["scan_valid"] = result["scan_valid"]

    def tick(self):
        if not self.outbox.empty():
            mode, result, error = self.outbox.get()
            self.busy.discard(mode)
            if error:
                self.set_error(mode, error)
            else:
                try:
                    transform = self.transform(result["frame"], result["stamp"])
                    (self.publish_rgbd if mode == "rgbd" else self.publish_radar)(result, transform)
                    with self.lock:
                        self.state["frames"][mode] += 1
                        self.state["timing_ms"][mode] = [round(v,2) for v in result["timing_ms"]]
                        self.state["errors"].pop(mode, None)
                        self.state["status"] = "live static perception"
                    self.metrics.write(json.dumps({"mode": mode, "stamp": result["stamp"], "timing_ms": result["timing_ms"],
                                                  "observations": len(result.get("objects", result.get("tracks",[])))})+"\n")
                except Exception as exc:
                    self.set_error(mode, str(exc))
        if self.scan is not None:
            scan = self.scan
            try:
                ranges = np.asarray(scan.ranges)[::3]
                angle = scan.angle_min+np.arange(len(scan.ranges))[::3]*scan.angle_increment
                valid = np.isfinite(ranges)&(ranges >= .15)&(ranges <= 6.)
                points = np.column_stack((ranges[valid]*np.cos(angle[valid]),ranges[valid]*np.sin(angle[valid]),np.zeros(valid.sum())))
                points = rigid_transform(points,self.transform(scan.header.frame_id,stamp(scan)))
                with self.lock:
                    self.state["scan"] = points.round(3).tolist()
                    self.state["errors"].pop("scan", None)
            except Exception as exc:
                self.set_error("scan", str(exc))
        now = time.monotonic()
        for mode in (self.turn, "rgbd" if self.turn == "radar" else "radar"):
            hz = self.args.rgbd_hz if mode == "rgbd" else self.args.radar_hz
            if mode in self.busy or hz <= 0 or now-self.last[mode] < 1/hz:
                continue
            try:
                request = self.ready_rgbd() if mode == "rgbd" else self.ready_radar()
            except Exception as exc:
                self.set_error(mode, str(exc))
                continue
            if not request:
                continue
            self.last[mode] = now
            self.last_stamp[mode] = request["stamp"]
            self.busy.add(mode)
            self.turn = "rgbd" if mode == "radar" else "radar"
            threading.Thread(target=run_worker, args=(self.args.session / f"{mode}.sock", request, self.outbox, mode), daemon=True).start()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--port", default=7866, type=int)
    parser.add_argument("--rgbd-hz", type=float, default=.5)
    parser.add_argument("--radar-hz", type=float, default=1.)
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

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        rclpy.spin(node)
    finally:
        server.shutdown()
        node.metrics.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
