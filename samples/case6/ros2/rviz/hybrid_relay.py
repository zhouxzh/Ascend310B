"""One-way depth/TF relay and desktop high-resolution OctoMap for case 6."""
from array import array
from collections import Counter, defaultdict
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import time

import cv2
import numpy as np
import rclpy
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.serialization import deserialize_message, serialize_message
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, LaserScan
from nav_msgs.msg import OccupancyGrid
from tf2_msgs.msg import TFMessage

HEADER = struct.Struct('<BI')
DURABLE = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
TOPICS = (
    ('/camera/hd/depth/image_raw/compressedDepth', CompressedImage, qos_profile_sensor_data),
    ('/camera/depth/camera_info', CameraInfo, qos_profile_sensor_data),
    ('/tf', TFMessage, QoSProfile(depth=100)),
    ('/tf_static', TFMessage, QoSProfile(depth=100, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    ('/map', OccupancyGrid, DURABLE),
    ('/scan', LaserScan, qos_profile_sensor_data),
    ('/local_costmap/costmap', OccupancyGrid, DURABLE),
)


def send(node):
    """Board side: only selected sensor/TF/map topics cross the SSH pipe."""
    last = {}
    last_fused = 0.0
    last_activity = None
    idle_timeout = float(os.environ.get('HYBRID_IDLE_TIMEOUT', '20'))

    def forward(index, message):
        nonlocal last_fused, last_activity
        topic = TOPICS[index][0]
        now = time.monotonic()
        if topic == '/scan':
            if now - last.get(topic, 0.) < 1 / 6.:
                return
            last[topic] = now
        elif topic == '/local_costmap/costmap':
            if now - last.get(topic, 0.) < .5:
                return
            last[topic] = now
        elif topic == '/tf_static':
            message = TFMessage(transforms=[
                t for t in message.transforms
                if (t.child_frame_id.startswith('camera_') and t.child_frame_id != 'camera_link')
                or t.child_frame_id == 'depth_scan'
                or (t.header.frame_id == 'map' and t.child_frame_id == 'odom_combined')])
            if not message.transforms:
                return
        data = serialize_message(message)
        sys.stdout.buffer.write(HEADER.pack(index, len(data)))
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        last_activity = time.monotonic()

    def stop_if_idle():
        if last_activity is not None and time.monotonic() - last_activity > idle_timeout:
            raise KeyboardInterrupt

    node.create_timer(1.0, stop_if_idle)

    for index, (name, kind, qos) in enumerate(TOPICS):
        if name == '/map':
            def raw_map(message):
                if time.monotonic() - last_fused > 5.0:
                    forward(4, message)

            def fused_map(message):
                nonlocal last_fused
                last_fused = time.monotonic()
                forward(4, message)

            node.create_subscription(kind, '/map', raw_map, qos)
            node.create_subscription(kind, '/room/fused_map', fused_map, qos)
        else:
            node.create_subscription(kind, name, partial(forward, index), qos)
    rclpy.spin(node)


def read_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = os.read(stream, size - len(data))
        if not chunk:
            raise EOFError('hybrid stream closed')
        data.extend(chunk)
    return bytes(data)


def spawn(name, argv, output_dir):
    log = (output_dir/(name + '.log')).open('wb')
    proc = subprocess.Popen([str(x) for x in argv], stdout=log, stderr=subprocess.STDOUT, env=os.environ.copy())
    return name, proc, log


def receive(node):
    """Desktop side: relay ROS messages, decode depth, build OctoMap and RViz."""
    output_dir = Path(os.environ.get('HYBRID_OUTPUT_DIR', '/output'))
    output_dir.mkdir(parents=True, exist_ok=True)
    resolution = float(os.environ.get('HYBRID_OCTOMAP_RES', '0.025'))
    decimation = int(os.environ.get('HYBRID_DECIMATION', '4'))
    minimum_mm = int(os.environ.get('HYBRID_DEPTH_MIN_MM', '400'))
    maximum_mm = int(os.environ.get('HYBRID_DEPTH_MAX_MM', '2000'))
    publishers = [node.create_publisher(kind, name, qos) for name, kind, qos in TOPICS]
    decoded_pub = node.create_publisher(Image, '/desktop/depth/decoded', qos_profile_sensor_data)
    counts = Counter()
    payload_bytes = Counter()
    first_seen = {}
    last_seen = {}
    decoded_ok = 0
    decoded_failed = 0
    info_size = None
    started = time.monotonic()
    capture = (output_dir/'desktop_stream.bin').open('wb')

    started_procs = []
    try:
        started_procs.append(spawn('desktop_robot_state', [
            '/opt/ros/humble/lib/robot_state_publisher/robot_state_publisher', '/robot/r550.urdf'], output_dir))
        started_procs.append(spawn('desktop_crop_decimate', [
            '/opt/ros/humble/lib/image_proc/crop_decimate_node', '--ros-args',
            '-r', '__node:=desktop_depth_decimate',
            '-r', 'in/image_raw:=/desktop/depth/decoded',
            '-r', 'in/camera_info:=/camera/depth/camera_info',
            '-r', 'out/image_raw:=/desktop/depth/decimated',
            '-r', 'out/camera_info:=/desktop/depth/decimated_info',
            '-p', f'decimation_x:={decimation}', '-p', f'decimation_y:={decimation}', '-p', 'queue_size:=1'],
            output_dir))
        started_procs.append(spawn('desktop_point_cloud', [
            '/opt/ros/humble/lib/depth_image_proc/point_cloud_xyz_node', '--ros-args',
            '-r', '__node:=desktop_depth_cloud',
            '-r', 'image_rect:=/desktop/depth/decimated',
            '-r', 'camera_info:=/desktop/depth/decimated_info',
            '-r', 'points:=/camera/preview/depth/points'], output_dir))
        started_procs.append(spawn('desktop_octomap', [
            '/opt/ros/humble/lib/octomap_server/octomap_server_node', '--ros-args',
            '-r', '__node:=desktop_octomap', '-r', 'cloud_in:=/camera/preview/depth/points',
            '-p', f'resolution:={resolution}', '-p', 'frame_id:=map',
            '-p', 'sensor_model.max_range:=2.0', '-p', 'occupancy_min_z:=0.04',
            '-p', 'occupancy_max_z:=1.0'], output_dir))
        started_procs.append(spawn('desktop_rviz', ['rviz2', '-d', '/robot/live.rviz'], output_dir))

        stream = sys.stdin.fileno()
        while all(proc.poll() is None for _, proc, _ in started_procs):
            if not select.select([stream], [], [], .5)[0]:
                continue
            header = read_exact(stream, HEADER.size)
            index, size = HEADER.unpack(header)
            if index >= len(TOPICS) or size > 64 * 1024 * 1024:
                raise ValueError('invalid hybrid stream header')
            data = read_exact(stream, size)
            capture.write(header)
            capture.write(data)
            msg = deserialize_message(data, TOPICS[index][1])
            publishers[index].publish(msg)
            name = TOPICS[index][0]
            counts[name] += 1
            payload_bytes[name] += size
            arrived = time.monotonic()
            first_seen.setdefault(name, arrived)
            last_seen[name] = arrived
            if index == 1:
                info_size = (msg.width, msg.height)
            if index == 0:
                try:
                    img = cv2.imdecode(np.frombuffer(bytes(msg.data[12:]), np.uint8), cv2.IMREAD_UNCHANGED)
                    if img is None or img.dtype != np.uint16 or img.ndim != 2:
                        raise ValueError('compressedDepth is not a 2-D uint16 PNG')
                    if info_size is not None and info_size != (img.shape[1], img.shape[0]):
                        raise ValueError(f'camera_info {info_size} != depth {(img.shape[1], img.shape[0])}')
                    depth = np.where((img >= minimum_mm) & (img <= maximum_mm), img, 0).astype('<u2', copy=False)
                    decoded = Image()
                    decoded.header = msg.header
                    decoded.height, decoded.width = depth.shape
                    decoded.encoding = '16UC1'
                    decoded.is_bigendian = 0
                    decoded.step = decoded.width * 2
                    decoded.data = array('B', depth.tobytes())
                    decoded_pub.publish(decoded)
                    decoded_ok += 1
                except Exception as error:
                    decoded_failed += 1
                    if decoded_failed <= 3:
                        node.get_logger().warning(f'depth decode failed: {error!r}')
    except (EOFError, BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        # Save while the desktop OctoMap server is still serving its tree.
        save = None
        octomap_alive = next((proc for name, proc, _ in started_procs
                              if name == 'desktop_octomap' and proc.poll() is None), None)
        if octomap_alive is not None and decoded_ok:
            try:
                save = subprocess.run([
                    '/opt/ros/humble/lib/octomap_server/octomap_saver_node', '--ros-args',
                    '-p', f'octomap_path:={output_dir / "desktop_final.bt"}'],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                    env=os.environ.copy())
            except subprocess.TimeoutExpired:
                save = None
        for name, proc, _ in reversed(started_procs):
            if proc.poll() is None:
                proc.terminate()
        for name, proc, log in reversed(started_procs):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
            log.close()
        capture.close()
        elapsed = time.monotonic() - started
        metrics = {
            'elapsed_s': elapsed,
            'received': dict(counts),
            'payload_bytes': dict(payload_bytes),
            'rate_hz': {
                name: (round((counts[name] - 1) / (last_seen[name] - first_seen[name]), 3)
                       if counts[name] > 1 and last_seen[name] > first_seen[name] else None)
                for name in counts
            },
            'active_span_s': {
                name: round(last_seen[name] - first_seen[name], 3) for name in counts
            },
            'receive_elapsed_s': (max(last_seen.values()) - min(first_seen.values())
                                  if last_seen else 0.),
            'decoded_ok': decoded_ok,
            'decoded_failed': decoded_failed,
            'resolution_m': resolution,
            'depth_decimation': decimation,
            'depth_min_mm': minimum_mm,
            'depth_max_mm': maximum_mm,
            'octomap_saved': bool(save is not None and save.returncode == 0),
            'octomap_saver_returncode': None if save is None else save.returncode,
            'octomap_saver_log': '' if save is None else save.stdout.decode('utf-8', 'replace')[-2000:],
            'exit_reasons': {name: proc.returncode for name, proc, _ in started_procs},
            'output_dir': str(output_dir),
        }
        map_path = output_dir/'desktop_final.bt'
        if map_path.exists():
            raw = map_path.read_bytes()
            metrics['octomap_bytes'] = len(raw)
            metrics['octomap_sha256'] = hashlib.sha256(raw).hexdigest()
        for name in ('desktop_stream.bin', 'motion_trace.csv'):
            path = output_dir/name
            if path.exists():
                metrics[name + '_bytes'] = path.stat().st_size
        (output_dir/'desktop_metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')


def stop_signal(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, stop_signal)
    rclpy.init(args=[])
    mode = sys.argv[1]
    node = rclpy.create_node('r550_hybrid_' + mode)
    try:
        {'send': send, 'receive': receive}[mode](node)
    except Exception:
        raise
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
