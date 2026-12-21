"""One-way SSH relay for the native mapping viewer."""
from functools import partial
import json
import os
import select
import struct
import subprocess
import sys
import threading
import time

import rclpy
from nav_msgs.msg import OccupancyGrid, Path as NavPath
from rclpy.executors import ExternalShutdownException
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.serialization import deserialize_message, serialize_message
from sensor_msgs.msg import CompressedImage, LaserScan, PointCloud2
from std_msgs.msg import UInt8MultiArray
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
    ('/perception/measured_surface', PointCloud2, qos_profile_sensor_data),
    ('/perception/mesh_rgbd', UInt8MultiArray, qos_profile_sensor_data),
    ('/perception/mesh_observation', UInt8MultiArray, qos_profile_sensor_data),
    ('/perception/mesh_completion_rgbd', UInt8MultiArray, qos_profile_sensor_data),
    ('/plan', NavPath, QoSProfile(depth=1)),
)


class LatestRelayQueue:
    """Bound display backpressure to one pending message per topic."""
    def __init__(self):
        self.condition = threading.Condition()
        self.pending = {}
        self.closed = False
        self.overwritten = 0
        self.sent = {}
        self.last_write = time.monotonic()
        self.max_write_seconds = 0.

    def put(self, index, message):
        with self.condition:
            if self.closed:
                return
            if index in self.pending:
                self.overwritten += 1
                if TOPICS[index][0] in ('/tf','/tf_static'):
                    # Different publishers own different child transforms.
                    # Coalesce by child so a newer scan does not erase another
                    # publisher's transform while the transport is blocked.
                    transforms = {t.child_frame_id:t for t in self.pending[index].transforms}
                    transforms.update({t.child_frame_id:t for t in message.transforms})
                    message = TFMessage(transforms=list(transforms.values()))
            self.pending[index] = message
            self.condition.notify()

    def pop(self):
        with self.condition:
            self.condition.wait_for(lambda: self.pending or self.closed)
            if self.closed:
                return None
            index = next(iter(self.pending))
            return index, self.pending.pop(index)

    def record(self, index, size, elapsed):
        with self.condition:
            name = TOPICS[index][0]
            self.sent[name] = self.sent.get(name,0) + size
            self.last_write = time.monotonic()
            self.max_write_seconds = max(self.max_write_seconds,elapsed)

    def snapshot(self):
        with self.condition:
            return {'sent_bytes':sum(self.sent.values()), 'topics':dict(self.sent),
                    'pending_topics':len(self.pending), 'overwritten':self.overwritten,
                    'max_write_ms':round(self.max_write_seconds*1000,1),
                    'last_write_age_s':round(time.monotonic()-self.last_write,2)}

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()


def selected_topics(profile, show_mesh):
    common = {'/map','/scan','/tf','/tf_static','/plan'}
    if show_mesh:
        common.update(('/camera/live/color/image_raw/compressed', '/perception/model_preview/compressed',
                       '/perception/mesh_rgbd', '/perception/mesh_observation'))
        if profile in ('auto','drow3','dr-spaam'):
            common.add('/perception/person_markers')
        if profile in ('auto','dfnet','fdct'):
            common.add('/perception/mesh_completion_rgbd')
        return common
    if profile == 'lidar':
        return common
    if profile == 'board-semantic':
        return common | {'/occupied_cells_vis_array', '/perception/semantic_points',
                         '/perception/semantic_markers', '/perception/person_markers',
                         '/perception/model_preview/compressed',
                         '/camera/live/color/image_raw/compressed'}
    if profile == 'rgbd':
        return common | {'/camera/preview/depth/points','/camera/live/color/image_raw/compressed',
                         '/occupied_cells_vis_array','/local_costmap/costmap'}
    return {name for name,_,_ in TOPICS if not name.startswith('/perception/mesh_')}


def select_displays(displays, profile, show_mesh):
    by_name = {display['Name']:display for display in displays}
    if not show_mesh:
        if profile == 'lidar':
            return [by_name[name] for name in ('Live map','Laser','R550','Navigation plan')]
        if profile == 'rgbd':
            return [by_name[name] for name in ('Live map','R550','Astra S 3D point cloud','OctoMap 3D occupancy','Astra S live RGB')]
        if profile == 'board-semantic':
            selected = [by_name[name] for name in ('Live map', 'Laser', 'Navigation plan', 'R550',
                        'OctoMap 3D occupancy', 'Semantic voxels', 'Semantic objects',
                        'Person tracks', 'Astra S live RGB', 'Model preview')]
            for display in selected:
                display['Enabled'] = display['Value'] = True
            by_name['Semantic voxels']['Style'] = 'Boxes'
            by_name['Semantic voxels']['Size (m)'] = .055
            by_name['Model preview']['Enabled'] = by_name['Model preview']['Value'] = False
            return selected
        return displays
    main = [by_name[name] for name in ('Mesh status and legend','Model fused mesh','R550')]
    if profile in ('auto','emsanet'):
        main.append(by_name['Model instance labels'])
    if profile in ('auto','drow3','dr-spaam'):
        main.append(by_name['Person tracks'])
    compare = ['TSDF color mesh']
    if profile in ('auto','emsanet'):
        compare.append('Semantic class mesh')
    for name, members in (('Navigation', ('Live map','Laser','Navigation plan','Observed camera path','Semantic grid')),
                          ('Compare surfaces', compare)):
        main.append({'Class':'rviz_common/Group', 'Name':name, 'Enabled':True, 'Value':True,
                     'Displays':[by_name[member] for member in members]})
    return main


def send(node):
    last_preview = {}
    last_transform = {}
    last_fused_map = 0.0
    outbox = LatestRelayQueue()
    started = time.monotonic()

    def write_stream():
        try:
            while True:
                entry = outbox.pop()
                if entry is None:
                    return
                index, message = entry
                before = time.monotonic()
                data = serialize_message(message)
                sys.stdout.buffer.write(HEADER.pack(index, len(data)))
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
                outbox.record(index,len(data)+HEADER.size,time.monotonic()-before)
        except Exception as exc:
            print(f'relay writer stopped: {exc}',file=sys.stderr,flush=True)
            rclpy.try_shutdown()

    writer = threading.Thread(target=write_stream,daemon=True)
    writer.start()

    def report():
        stats = outbox.snapshot()
        stats['elapsed_s'] = round(time.monotonic()-started,2)
        print('relay_stats '+json.dumps(stats),file=sys.stderr,flush=True)

    node.create_timer(5.,report)
    def forward(index, message):
        topic = TOPICS[index][0]
        if topic in ('/scan','/local_costmap/costmap','/occupied_cells_vis_array'):
            now = time.monotonic()
            board_view = os.environ.get('CASE6_RVIZ_PROFILE') == 'board-semantic'
            interval = {'/scan':.5 if board_view else 1/6,'/local_costmap/costmap':.5,
                        '/occupied_cells_vis_array':2. if board_view else 1.}[topic]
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
        outbox.put(index,message)

    enabled = selected_topics(os.environ.get('CASE6_RVIZ_PROFILE','default'), os.environ.get('CASE6_MESH') == '1')
    for index, (name, message_type, qos) in enumerate(TOPICS):
        if name not in enabled:
            continue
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
    try:
        rclpy.spin(node)
    finally:
        outbox.close()
        writer.join(timeout=1.)


def read_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = os.read(stream, size - len(data))
        if not chunk:
            raise EOFError('Mapping stream closed')
        data.extend(chunk)
    return bytes(data)


def receive(node):
    profile = os.environ.get('CASE6_RVIZ_PROFILE','default')
    show_mesh = os.environ.get('CASE6_MESH') == '1'
    enabled = selected_topics(profile,show_mesh)
    publishers = [node.create_publisher(kind,name,qos) if name in enabled else None for name,kind,qos in TOPICS]
    # All fixed links displayed here come from the same local URDF as RobotModel.
    model = subprocess.Popen(['/opt/ros/humble/lib/robot_state_publisher/robot_state_publisher',
                              '/robot/r550.urdf'])
    mesh = None
    try:
        config = '/robot/live.rviz'
        show_rgb = os.environ.get('CASE6_SHOW_RGB') == '1'
        static_semantic = os.environ.get('CASE6_STATIC_SEMANTIC') == '1'
        live_semantic = os.environ.get('CASE6_LIVE_SEMANTIC') == '1'
        if show_mesh:
            mesh = subprocess.Popen([sys.executable, '-u', '/robot/mesh_fusion.py'])
        if show_rgb or static_semantic or live_semantic or show_mesh or profile != 'default':
            from pathlib import Path
            import yaml
            settings = yaml.safe_load(Path(config).read_text())
            for display in settings['Visualization Manager']['Displays']:
                if show_rgb and display['Name']=='Astra S live RGB':
                    display['Enabled'] = display['Value'] = True
                if (static_semantic or live_semantic) and display['Name'] in ('Measured RGB-D surface', 'Semantic voxels', 'Semantic objects', 'Person tracks', 'Semantic grid', 'Model preview'):
                    display['Enabled'] = display['Value'] = True
                if (static_semantic or live_semantic) and display['Name'] in ('OctoMap 3D occupancy', 'Astra S 3D point cloud', 'Local obstacle costmap'):
                    display['Enabled'] = display['Value'] = False
                if static_semantic and display['Name'] in ('Live map', 'Local obstacle costmap', 'OctoMap 3D occupancy', 'Astra S 3D point cloud'):
                    display['Enabled'] = display['Value'] = False
                if static_semantic and display['Name'] == 'Semantic voxels':
                    display['Enabled'] = display['Value'] = False
                if static_semantic and display['Name'] == 'Measured RGB-D surface':
                    display['Size (m)'] = .012
                if show_mesh and display['Name'] in ('Model fused mesh', 'Mesh status and legend', 'Model instance labels', 'Observed camera path'):
                    display['Enabled'] = display['Value'] = True
                if show_mesh and display['Name'] in ('Measured RGB-D surface', 'Semantic voxels', 'Semantic objects', 'TSDF color mesh'):
                    display['Enabled'] = display['Value'] = False
                if show_mesh and display['Name'] in ('Astra S live RGB', 'Model preview'):
                    display['Enabled'] = display['Value'] = False
                if show_mesh and not static_semantic and display['Name'] == 'Live map':
                    display['Alpha'] = .35
                if show_mesh and not static_semantic and display['Name'] == 'Navigation plan':
                    display['Enabled'] = display['Value'] = True
                if show_mesh and display['Name'] == 'Laser':
                    display['Size (m)'] = .015
                if profile == 'lidar' and display['Name'] == 'Navigation plan':
                    display['Enabled'] = display['Value'] = True
                if profile == 'rgbd' and display['Name'] == 'Astra S live RGB':
                    display['Enabled'] = display['Value'] = True
            settings['Visualization Manager']['Displays'] = select_displays(settings['Visualization Manager']['Displays'], profile, show_mesh)
            if show_mesh:
                # Keep the image dashboard and display controls spacious on the
                # left; saved camera views remain available in the Views panel.
                settings['Panels'] = [panel for panel in settings['Panels'] if panel['Name'] != 'Views']
                settings['Window Geometry'].update({'Width':1500, 'Height':960, 'X':15, 'Y':15})
                settings['Visualization Manager']['Global Options']['Frame Rate'] = 12
            if static_semantic:
                view = settings['Visualization Manager']['Views']['Current']
                near_mesh = show_mesh and int(os.environ.get('CASE6_MESH_MAX_DEPTH_MM','4000')) <= 2000
                view.update({'Target Frame': 'map', 'Distance': 2.8 if near_mesh else 3.8 if show_mesh else 2.6,
                             'Focal Point': {'X': 1.2 if near_mesh else 2.6 if show_mesh else 1.0, 'Y': 0., 'Z': .75},
                             'Pitch': .30, 'Yaw': 2.8})
            elif show_mesh:
                view = settings['Visualization Manager']['Views']['Current']
                view.update({'Target Frame':'map', 'Distance':6.,
                             'Focal Point':{'X':0.,'Y':0.,'Z':.65}, 'Pitch':.75, 'Yaw':2.8})
            config = '/tmp/r550-live-semantic.rviz' if static_semantic or live_semantic else '/tmp/r550-live-rgb.rviz'
            Path(config).write_text(yaml.safe_dump(settings,sort_keys=False))
        viewer = subprocess.Popen(['rviz2', '-d', config])
        try:
            stream = sys.stdin.fileno()
            while viewer.poll() is None and model.poll() is None:
                if mesh is not None and mesh.poll() is not None:
                    raise RuntimeError(f'desktop mesh process exited: {mesh.returncode}')
                if not select.select([stream], [], [], 0.5)[0]:
                    continue
                try:
                    header = read_exact(stream, HEADER.size)
                    index, size = HEADER.unpack(header)
                    if index >= len(TOPICS) or size > 64 * 1024 * 1024:
                        raise ValueError('Invalid mapping stream header')
                    data = read_exact(stream, size)
                except EOFError:
                    if show_mesh:
                        print('Mapping stream disconnected; retaining the last mesh for inspection.', file=sys.stderr, flush=True)
                        viewer.wait()
                    break
                if publishers[index] is not None:
                    publishers[index].publish(deserialize_message(data, TOPICS[index][1]))
        finally:
            viewer.terminate()
            viewer.wait()
    finally:
        if mesh is not None:
            mesh.terminate()
            mesh.wait()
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
