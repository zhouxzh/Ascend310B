"""One-way SSH relay for the native mapping viewer."""
from functools import partial
import os
import select
import struct
import subprocess
import sys
import time

import rclpy
from nav_msgs.msg import OccupancyGrid
from rclpy.executors import ExternalShutdownException
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.serialization import deserialize_message, serialize_message
from sensor_msgs.msg import CompressedImage, LaserScan, PointCloud2
from tf2_msgs.msg import TFMessage
from visualization_msgs.msg import MarkerArray

HEADER = struct.Struct('<BI')
TOPICS = (
    ('/map', OccupancyGrid, QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    ('/scan', LaserScan, qos_profile_sensor_data),
    ('/tf', TFMessage, QoSProfile(depth=100)),
    ('/local_costmap/costmap', OccupancyGrid, QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    ('/camera/preview/depth/points', PointCloud2, qos_profile_sensor_data),
    ('/tf_static', TFMessage, QoSProfile(depth=100, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    ('/occupied_cells_vis_array', MarkerArray, QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    ('/camera/live/color/image_raw/compressed', CompressedImage, qos_profile_sensor_data),
    ('/perception/semantic_points', PointCloud2, qos_profile_sensor_data),
    ('/perception/semantic_markers', MarkerArray, QoSProfile(depth=2)),
    ('/perception/person_markers', MarkerArray, QoSProfile(depth=2)),
    ('/perception/model_preview/compressed', CompressedImage, qos_profile_sensor_data),
)


def send(node):
    last_preview = {}
    last_transform = {}
    last_fused_map = 0.0
    def forward(index, message):
        topic = TOPICS[index][0]
        if topic in ('/scan','/local_costmap/costmap','/occupied_cells_vis_array'):
            now = time.monotonic()
            interval = {'/scan':1/6,'/local_costmap/costmap':.5,'/occupied_cells_vis_array':1.}[topic]
            if now-last_preview.get(topic,0.) < interval:
                return
            last_preview[topic] = now
        elif topic == '/tf':
            # The display trajectory only needs a representative transform
            # per child at 10 Hz. Navigation consumes the original TF stream.
            now = time.monotonic()
            transforms = []
            for transform in message.transforms:
                child = transform.child_frame_id
                if now-last_transform.get(child,0.) >= .1:
                    transforms.append(transform)
                    last_transform[child] = now
            if not transforms:
                return
            message = TFMessage(transforms=transforms)
        elif topic == '/tf_static':
            # The local URDF already publishes the chassis and camera mount.
            message = TFMessage(transforms=[t for t in message.transforms
                                             if (t.child_frame_id.startswith('camera_')
                                                 and t.child_frame_id != 'camera_link')
                                             or t.child_frame_id == 'depth_scan'
                                             or (t.header.frame_id == 'map' and t.child_frame_id == 'odom_combined')
                                             or (os.environ.get('CASE6_STATIC_SEMANTIC') == '1'
                                                 and t.header.frame_id == 'map' and t.child_frame_id == 'base_footprint')])
            if not message.transforms:
                return
        data = serialize_message(message)
        sys.stdout.buffer.write(HEADER.pack(index, len(data)))
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    for index, (name, message_type, qos) in enumerate(TOPICS):
        if name == '/map':
            # Show the exact occupancy map used by fusion-aware exploration.
            # The laser-only session continues to display its SLAM map.
            def raw_map(message):
                if time.monotonic() - last_fused_map > 5.0:
                    forward(0, message)

            def fused_map(message):
                nonlocal last_fused_map
                last_fused_map = time.monotonic()
                forward(0, message)

            node.create_subscription(message_type, name, raw_map, qos)
            node.create_subscription(message_type, '/room/fused_map', fused_map, qos)
            continue
        # Reuse the edge mapping branch instead of subscribing to all depth frames.
        source = '/room/octomap_points' if name == '/camera/preview/depth/points' else name
        node.create_subscription(message_type, source, partial(forward, index), qos)
    rclpy.spin(node)


def read_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = os.read(stream, size - len(data))
        if not chunk:
            raise EOFError('Mapping stream closed')
        data.extend(chunk)
    return bytes(data)


def receive(node):
    publishers = [node.create_publisher(kind, name, qos) for name, kind, qos in TOPICS]
    # All fixed links displayed here come from the same local URDF as RobotModel.
    model = subprocess.Popen(['/opt/ros/humble/lib/robot_state_publisher/robot_state_publisher',
                              '/robot/r550.urdf'])
    try:
        config = '/robot/live.rviz'
        show_rgb = os.environ.get('CASE6_SHOW_RGB') == '1'
        static_semantic = os.environ.get('CASE6_STATIC_SEMANTIC') == '1'
        live_semantic = os.environ.get('CASE6_LIVE_SEMANTIC') == '1'
        if show_rgb or static_semantic or live_semantic:
            from pathlib import Path
            import yaml
            settings = yaml.safe_load(Path(config).read_text())
            for display in settings['Visualization Manager']['Displays']:
                if show_rgb and display['Name']=='Astra S live RGB':
                    display['Enabled'] = display['Value'] = True
                if (static_semantic or live_semantic) and display['Name'] in ('Semantic voxels', 'Semantic objects', 'Person tracks', 'Semantic grid', 'Model preview'):
                    display['Enabled'] = display['Value'] = True
                if static_semantic and display['Name'] in ('Live map', 'Local obstacle costmap', 'OctoMap 3D occupancy', 'Astra S 3D point cloud'):
                    display['Enabled'] = display['Value'] = False
            config = '/tmp/r550-live-semantic.rviz' if static_semantic or live_semantic else '/tmp/r550-live-rgb.rviz'
            Path(config).write_text(yaml.safe_dump(settings,sort_keys=False))
        viewer = subprocess.Popen(['rviz2', '-d', config])
        try:
            stream = sys.stdin.fileno()
            while viewer.poll() is None and model.poll() is None:
                if not select.select([stream], [], [], 0.5)[0]:
                    continue
                header = read_exact(stream, HEADER.size)
                index, size = HEADER.unpack(header)
                if index >= len(TOPICS) or size > 64 * 1024 * 1024:
                    raise ValueError('Invalid mapping stream header')
                data = read_exact(stream, size)
                publishers[index].publish(deserialize_message(data, TOPICS[index][1]))
        finally:
            viewer.terminate()
            viewer.wait()
    finally:
        model.terminate()
        model.wait()


if __name__ == '__main__':
    rclpy.init(args=[])
    mode = sys.argv[1]
    node = rclpy.create_node('r550_map_' + mode)
    try:
        {'send': send, 'receive': receive}[mode](node)
    except (KeyboardInterrupt, ExternalShutdownException, BrokenPipeError):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
