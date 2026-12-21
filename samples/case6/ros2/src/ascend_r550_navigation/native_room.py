"""R550 native Nav2 session. Only the collision monitor publishes to the driver."""
import argparse
import copy
import csv
import math
import os
from pathlib import Path
import signal
import statistics
import struct
import subprocess as sp
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[2]
sys.path.insert(0, str(CASE/'vision'))
from semantic_models import MODELS, model_path, validate_sensor
CFG = HERE/'config'
EXTERNAL = CASE/'ros2/external'
DRIVER = EXTERNAL/'room_driver/install/lib/ascend_r550_driver/r550_driver'
EXPLORER = EXTERNAL/'room_explorer/install/explore_lite/lib/explore_lite/explore'
RTABMAP_ROOT = EXTERNAL/'rtabmap_humble/root'
RTABMAP_PREFIX = RTABMAP_ROOT/'opt/ros/humble'
COLLISION_ESCAPE = EXTERNAL/'nav2_collision_escape/install'
ATLAS = CASE/'ros2/lidar_ws/install/lslidar_driver'
if not ATLAS.is_dir():
    ATLAS = Path('/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/install/lslidar_driver')
ROS = Path('/opt/ros/humble/lib')
SAFE = '/room/safe_cmd_vel'
DEPTH_SUPERVISOR_TIMEOUT = 2.5
DEPTH_RECOVERY_STABLE_SECONDS = 1.5
BOUNDARY_POSE_MAX_AGE = 2.0
RETURN_XY_TOLERANCE = .08
RETURN_RESIDUAL_LIMIT = .12
PORT = '/dev/wheeltec_controller'
LIDAR_PORT = '/dev/wheeltec_lidar'
now = time.monotonic


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


class DriverDisabled(RuntimeError):
    """The supervisor must pause motion and evaluate the driver fault."""


class DepthUnavailable(DriverDisabled):
    pass


def recovery_allowed(reason, recoveries, total=0):
    return recoveries < 3 and total < 12 and reason in {
        'stale_command', 'stale_feedback', 'overspeed', 'stale_scan', 'sensor_hold'}


def return_home_requested(status, goal_limit_reached, quick_demo=False):
    return quick_demo or status == 'exploration_complete' or (
        status == 'exploration_paused' and goal_limit_reached)


def check_strip_pose(position, radius, age, strip, radius_limit):
    require(0 <= age < BOUNDARY_POSE_MAX_AGE, 'exploration boundary pose overdue')
    require(-strip[0] <= position <= strip[1], 'robot position crossed the confirmed exploration strip')
    if radius_limit is not None:
        require(0 <= radius <= radius_limit, 'robot position crossed the quick-demo radius')


def boundary_pose_age(ros_now_ns, stamp, received_age):
    source_age = (ros_now_ns-stamp[0]*10**9-stamp[1])/1e9
    require(source_age >= -.25, 'exploration boundary pose timestamp is in the future')
    return max(received_age, source_age)


def valid_depth_cloud(msg, ros_now_ns, previous_stamp,
                      optical_frame='camera_depth_optical_frame'):
    stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
    age = (ros_now_ns - stamp) / 10**9
    if (stamp <= previous_stamp or not -.05 <= age < 1.
            or msg.header.frame_id != optical_frame
            or not msg.width or not msg.height or msg.point_step < 4
            or msg.row_step < msg.width * msg.point_step
            or len(msg.data) < msg.height * msg.row_step):
        return None
    z = next((f for f in msg.fields if f.name == 'z' and f.datatype == 7
              and f.count == 1 and 0 <= f.offset <= msg.point_step - 4), None)
    if z is None:
        return None
    # A fresh, correctly formed cloud can have no returns (range limit, glass,
    # or a nearby object). Track measurement coverage independently of transport.
    total = msg.width * msg.height
    stride = max(1, total // 256)
    valid = samples = 0
    fmt = '>f' if msg.is_bigendian else '<f'
    for index in range(0, total, stride):
        row, col = divmod(index, msg.width)
        depth = struct.unpack_from(fmt, msg.data, row * msg.row_step +
                                   col * msg.point_step + z.offset)[0]
        samples += 1
        valid += math.isfinite(depth) and depth > 0
    return stamp, max(0., age), valid, samples


def boot():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--supervised', action='store_true', help='enable physical motion')
    mode.add_argument('--stop', action='store_true', help='stop the active native session')
    mode.add_argument('--return-home', action='store_true', help='request return in a bounded live session')
    parser.add_argument('--rgbd', action='store_true', help='fuse the front Astra S depth cloud')
    parser.add_argument('--sensor', choices=('lidar','fusion','depth'),
                        help='select independent navigation sensor mode')
    parser.add_argument('--localization',choices=('wheel-imu','rtabmap'),default='wheel-imu',
                        help='RTAB-Map for any sensor mode; default retains existing localization')
    parser.add_argument('--rgb-preview', action='store_true', help='publish a throttled JPEG front camera preview')
    parser.add_argument('--align-depth', action='store_true', help='use the same registered RGB-D camera geometry across model comparisons')
    parser.add_argument('--perception-rgbd', action='store_true', help='enable registered RGB-D for semantics and preview during laser-only navigation')
    parser.add_argument('--perception-3d', action='store_true', help='accumulate independent RGB-D OctoMap and semantic voxels without adding depth to Nav2')
    parser.add_argument('--desktop-mesh-hz', type=float, default=0., help='transfer registered RGB-D directly to desktop TSDF at this rate')
    parser.add_argument('--semantic-model', choices=MODELS, help='select one NPU perception model for map visualization')
    parser.add_argument('--semantic-navigation', action='store_true', help='use fresh person observations as a Nav2 speed advisory in fusion mode')
    parser.add_argument('--semantic-hz', type=float, help='override the selected perception model update limit')
    parser.add_argument('--voice', action='store_true', help='play local Mandarin motion and task prompts')
    parser.add_argument('--voice-device', default='plughw:CARD=Device,DEV=0')
    parser.add_argument('--depth-memory', action='store_true',
                        help='fuse OctoMap obstacle memory into navigation and exploration maps')
    parser.add_argument('--explore-radius', type=float, default=0.,
                        help='bound exploration around its starting pose (m), then return home')
    parser.add_argument('--explore-strip', type=float, nargs=3, metavar=('REAR_M','FRONT_M','YAW_DEG'),
                        help='use two wall-parallel limits relative to the initial base pose; sides remain open')
    parser.add_argument('--quick-demo', action='store_true', help='visit two nearby measured-free viewpoints then return')
    parser.add_argument('--max-explore-goals', type=int, default=0,
                        help='return after this many successful exploration goals, or earlier if no frontier remains')
    parser.add_argument('--depth-width', type=int, choices=(320,640), default=640,
                        help='native depth width; height follows the 4:3 sensor mode')
    parser.add_argument('--depth-fps', type=int, choices=(15,30), default=30,
                        help='depth camera acquisition rate; 15 Hz requires board sensor verification')
    parser.add_argument('--throttle-rgbd', action='store_true', help='limit camera data delivered to the desktop semantic bridge')
    parser.add_argument('--octomap-resolution', type=float, default=0.05,
                        help='board OctoMap voxel resolution in metres')
    parser.add_argument('--octomap-hz', type=float, help='override only the 3D display map integration rate')
    parser.add_argument('--hybrid-3d', action='store_true',
                        help='also publish throttled compressed depth for desktop high-resolution mapping')
    parser.add_argument('--hd-depth-hz', type=float, default=5.,
                        help='compressed depth rate for the desktop mapping branch')
    parser.add_argument('--check-seconds', type=float, default=0.,
                        help='minimum disabled-motion observation time after exploration starts')
    parser.add_argument('--check-shared-cpu', action='store_true',
                        help='compare CPU scheduling with all cores shared in disabled-motion checks')
    args = parser.parse_args()
    if args.sensor is None:
        args.sensor = 'fusion' if args.rgbd else 'lidar'
    elif args.rgbd and args.sensor != 'fusion':
        parser.error('--rgbd is compatible only with --sensor fusion')
    args.rgbd = args.sensor != 'lidar'
    try:
        validate_sensor(args.semantic_model, args.sensor, args.perception_rgbd)
    except ValueError as exc:
        parser.error(str(exc))
    if args.semantic_hz is not None and (not args.semantic_model or not math.isfinite(args.semantic_hz) or not 0 < args.semantic_hz <= 5):
        parser.error('--semantic-hz requires --semantic-model and a finite rate in (0,5]')
    if args.sensor == 'depth':
        args.depth_memory = True
    if args.localization == 'rtabmap' and args.sensor == 'fusion':
        args.depth_memory = True
    if args.depth_memory and not args.rgbd:
        parser.error('--depth-memory requires --rgbd')
    if args.perception_rgbd and (args.sensor != 'lidar' or args.localization != 'wheel-imu'):
        parser.error('--perception-rgbd requires laser-only navigation and wheel-imu localization')
    if args.perception_3d and not args.perception_rgbd:
        parser.error('--perception-3d requires --perception-rgbd')
    if not math.isfinite(args.desktop_mesh_hz) or not 0 <= args.desktop_mesh_hz <= 10:
        parser.error('--desktop-mesh-hz must be in [0,10]')
    if args.desktop_mesh_hz and (not (args.perception_rgbd or args.sensor == 'fusion') or not args.semantic_model or args.perception_3d):
        parser.error('--desktop-mesh-hz requires RGB-D and --semantic-model, without --perception-3d')
    if args.throttle_rgbd and not args.desktop_mesh_hz:
        parser.error('--throttle-rgbd requires --desktop-mesh-hz')
    if args.semantic_navigation and (args.sensor != 'fusion' or not args.semantic_model):
        parser.error('--semantic-navigation requires --sensor fusion and --semantic-model')
    if args.rgb_preview and not (args.rgbd or args.perception_rgbd):
        parser.error('--rgb-preview requires an enabled camera')
    if args.align_depth and not (args.rgbd or args.perception_rgbd):
        parser.error('--align-depth requires an enabled camera')
    if not math.isfinite(args.octomap_resolution) or args.octomap_resolution <= 0:
        parser.error('--octomap-resolution must be positive and finite')
    if args.octomap_hz is not None and (not (args.rgbd or args.perception_3d) or not math.isfinite(args.octomap_hz) or not 0 < args.octomap_hz <= 5):
        parser.error('--octomap-hz requires RGB-D and a finite rate in (0,5]')
    if args.hybrid_3d and not args.rgbd:
        parser.error('--hybrid-3d requires --rgbd')
    if not math.isfinite(args.hd_depth_hz) or not 1. <= args.hd_depth_hz <= 30.:
        parser.error('--hd-depth-hz must be between 1 and 30')
    if not math.isfinite(args.explore_radius) or args.explore_radius < 0:
        parser.error('--explore-radius must be nonnegative and finite')
    if args.explore_strip is not None:
        rear, front, yaw = args.explore_strip
        if not all(map(math.isfinite,args.explore_strip)) or rear <= 0 or front <= 0:
            parser.error('--explore-strip distances must be positive and finite')
        if not args.explore_radius:
            args.explore_radius = rear+front
    if args.quick_demo and (args.explore_strip is None or not args.supervised
                            or not (args.desktop_mesh_hz or args.sensor == 'fusion' or (args.rgbd and args.semantic_model))):
        parser.error('--quick-demo requires supervised strip exploration and 3D mapping')
    if args.max_explore_goals < 0 or (args.max_explore_goals and not args.explore_radius):
        parser.error('--max-explore-goals requires bounded exploration and a nonnegative count')
    if not math.isfinite(args.check_seconds) or args.check_seconds < 0 or (args.supervised and args.check_seconds):
        parser.error('--check-seconds requires disabled-motion mode and a nonnegative value')
    if args.check_shared_cpu and (args.supervised or args.check_seconds <= 0):
        parser.error('--check-shared-cpu requires a timed disabled-motion check')
    require(os.environ.get('CONDA_DEFAULT_ENV')=='ascend' and
            CASE==Path('/home/HwHiAiUser/Ascend310B/samples/case6'), 'wrong case or environment')
    root = CASE/'docs/evidence/8T/driver/nav'
    require(root.resolve()==root,'unexpected report root')
    if args.stop or args.return_home:
        command = 'STOP' if args.stop else 'RETURN'
        requested = False
        for session_dir in root.glob('*-native'):
            if session_dir.resolve()==session_dir and (session_dir/'RUNNING').is_file():
                if args.return_home and not (session_dir/'BOUNDED').is_file():
                    continue
                (session_dir/command).touch(exist_ok=True)
                requested = True
                print(command, 'requested',session_dir)
        if args.return_home and not requested:
            parser.error('no bounded live session available for return')
        return
    if args.semantic_model:
        model_path(CASE, args.semantic_model)
    devices = [(PORT,'0002')]
    if args.sensor != 'depth':
        devices.append((LIDAR_PORT,'0001'))
    for device,serial in devices:
        tty = Path(device).resolve(strict=True).name
        require(Path('/sys/class/tty',tty,'device/../serial').read_text().strip()==serial,'wrong device')
        require(sp.run(['fuser',device]).returncode==1,'serial busy')
    folder = root/(time.strftime('%Y%m%d-%H%M%S')+('-native' if args.supervised else '-native-check'))
    folder.mkdir()
    print(folder,flush=True)
    env = dict(PATH='/usr/bin:/bin',HOME=os.environ['HOME'],ROS_LOCALHOST_ONLY='1',
               RMW_IMPLEMENTATION='rmw_cyclonedds_cpp',
               CYCLONEDDS_URI='file://'+str(CFG/'cyclonedds_room.xml'),
               ROS_DOMAIN_ID='90',ROS_LOG_DIR=str(folder/'ros'),PYTHONNOUSERSITE='1',
               OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    os.execve('/bin/bash',['bash','-ec',
        'source /opt/ros/humble/setup.bash; source "$1/local_setup.bash"; shift; exec /usr/bin/python3 -Bu "$@"',
        'room',str(EXTERNAL/'explore_326cf8a0/install'),str(HERE/'native_room.py'),
        '--worker',str(folder),*(['--rgbd'] if args.rgbd else []),
        *(['--depth-only'] if args.sensor=='depth' else []),
        '--localization',args.localization,
        *(['--rgb-preview'] if args.rgb_preview else []),
        *(['--align-depth'] if args.align_depth else []),
        *(['--perception-rgbd'] if args.perception_rgbd else []),
        *(['--perception-3d'] if args.perception_3d else []),
        '--desktop-mesh-hz',str(args.desktop_mesh_hz),
        *(['--semantic-model',args.semantic_model] if args.semantic_model else []),
        *(['--semantic-navigation'] if args.semantic_navigation else []),
        *(['--semantic-hz',str(args.semantic_hz)] if args.semantic_hz is not None else []),
        *(['--voice'] if args.voice else []),'--voice-device',args.voice_device,
        *(['--depth-memory'] if args.depth_memory else []),
        '--explore-radius',str(args.explore_radius),
        *(['--explore-strip',*map(str,args.explore_strip)] if args.explore_strip is not None else []),
        *(['--quick-demo'] if args.quick_demo else []),
        '--max-explore-goals',str(args.max_explore_goals),
        '--depth-width',str(args.depth_width),'--depth-fps',str(args.depth_fps),'--check-seconds',str(args.check_seconds),
        *(['--check-shared-cpu'] if args.check_shared_cpu else []),
        *(['--throttle-rgbd'] if args.throttle_rgbd else []),
        *(['--hybrid-3d'] if args.hybrid_3d else []),
        '--hd-depth-hz',str(args.hd_depth_hz),
        '--octomap-resolution',str(args.octomap_resolution),
        *(['--octomap-hz',str(args.octomap_hz)] if args.octomap_hz is not None else [])],env)


def session(folder, rgbd=False, depth_width=640, check_seconds=0., depth_memory=False,
            explore_radius=0., max_explore_goals=0, hybrid_3d=False, hd_depth_hz=5.,
            octomap_resolution=0.05, rgb_preview=False, depth_only=False,
            localization='wheel-imu', voice_enabled=False, voice_device='plughw:CARD=Device,DEV=0',
            semantic_model=None, semantic_hz=None, align_depth=False, octomap_hz=None, perception_rgbd=False, perception_3d=False,
            desktop_mesh_hz=0., explore_strip=None, quick_demo=False, semantic_navigation=False, depth_fps=30,
            throttle_rgbd=False, check_shared_cpu=False):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy, ReliabilityPolicy
    from rclpy.action import ActionClient
    from rclpy.executors import SingleThreadedExecutor
    from nav2_msgs.action import NavigateToPose, Spin
    from lifecycle_msgs.srv import ChangeState
    from rcl_interfaces.srv import SetParametersAtomically
    from rclpy.parameter import Parameter
    from std_srvs.srv import Trigger, SetBool
    from std_msgs.msg import Bool, String
    from sensor_msgs.msg import Imu, PointCloud2
    from geometry_msgs.msg import PoseStamped, Twist
    from nav_msgs.msg import OccupancyGrid, Odometry
    from action_msgs.msg import GoalStatus, GoalStatusArray
    from rclpy.time import Time
    from tf2_ros import Buffer, TransformListener
    if not quick_demo:
        from explore_lite_msgs.msg import ExploreStatus
    from mapping import bounded_grid, bounded_strip, strip_viewpoints, known_forward_corridor, merge_depth_projection, merge_occupied_grid, return_checkpoints, save_grid
    require(folder.parent==CASE/'docs/evidence/8T/driver/nav' and folder.resolve()==folder
            and os.environ['ROS_LOCALHOST_ONLY']=='1' and os.environ['ROS_DOMAIN_ID']=='90','bad session')
    live = folder.name.endswith('-native')
    require(not check_shared_cpu or not live, 'shared CPU check requires disabled motion')
    use_rtabmap = localization == 'rtabmap'
    directional_escape = not depth_only and (explore_strip is not None or use_rtabmap and rgbd)
    semantic_mode = MODELS[semantic_model][0] if semantic_model else None
    # Keep the same depth pipeline and map freshness checks for the no-model control.
    board_semantic = bool((semantic_model or quick_demo) and rgbd and not desktop_mesh_hz)
    semantic_geometry = bool(desktop_mesh_hz or board_semantic)
    low_rate_rgbd = bool(desktop_mesh_hz or board_semantic)
    aligned = use_rtabmap or align_depth or board_semantic or semantic_mode == 'rgbd' or perception_rgbd or bool(desktop_mesh_hz)
    optical_frame = 'camera_color_optical_frame' if aligned else 'camera_depth_optical_frame'
    print('sensor mode', 'depth' if depth_only else 'fusion' if rgbd else 'lidar',flush=True)
    if perception_rgbd:
        print('RGB-D enabled for perception only; Nav2 and collision monitor consume physical laser',flush=True)
    if perception_3d:
        print('Independent 3D occupancy and semantic voxel mapping enabled',flush=True)
    print('localization',localization if use_rtabmap or depth_only else 'laser-slam',flush=True)
    cores = sorted(os.sched_getaffinity(0))
    if len(cores) >= 3 and not check_shared_cpu:
        os.sched_setaffinity(0, cores[:-1])
    print('CPU scheduling', 'shared (static diagnostic)' if check_shared_cpu else 'reserved I/O core', cores, flush=True)
    rclpy.init(args=[])
    node = rclpy.create_node('room_session')
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    health_node = rclpy.create_node('room_health')
    health_executor = SingleThreadedExecutor()
    health_executor.add_node(health_node)
    children = {}
    activated = []
    state = {}
    gyro = []
    bias = None
    active = False
    durable = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
    latest_sensor = QoSProfile(depth=1,reliability=ReliabilityPolicy.BEST_EFFORT)
    imu_pub = node.create_publisher(Imu,'/nav_imu',5)
    started = now()
    from resource_sample import ResourceSampler
    resources = ResourceSampler(folder,started,cores,children,state)
    from voice_prompts import VoicePrompts
    voice = VoicePrompts(HERE/'audio',voice_device,folder/'voice.log',enabled=voice_enabled)

    def set_voice(request, response):
        voice.set_enabled(request.data)
        response.success = True
        response.message = 'voice enabled' if request.data else 'voice disabled'
        return response

    node.create_service(SetBool,'/room/voice_enabled',set_voice)
    trace = (folder/'motion_trace.csv').open('w',newline='',buffering=1)
    writer = csv.writer(trace)
    writer.writerow(['t_s','kind','vx_mps','wz_radps','gyro_z_radps'])

    def trace_row(kind,vx='',wz='',gz=''):
        writer.writerow([f'{now()-started:.6f}',kind,vx,wz,gz])

    def imu(msg):
        trace_row('imu','','',f'{msg.angular_velocity.z:.6f}')
        if bias is None:
            gyro.append(msg.angular_velocity.z)
        else:
            msg.angular_velocity.z -= bias
            msg.angular_velocity_covariance[8] = .0001
            state['actual_yaw_rate'] = msg.angular_velocity.z
            state['yaw_rate_stamp'] = now()
            imu_pub.publish(msg)

    def output(msg):
        trace_row('cmd',f'{msg.linear.x:.6f}',f'{msg.angular.z:.6f}')
        state['last'] = (msg.linear.x,msg.angular.z)
        state['cmd_revision'] = state.get('cmd_revision',0)+1
        if voice and state.get('enabled'):
            voice.motion(msg.linear.x,msg.angular.z)
        if any(state['last']) and 'moving' not in state:
            state['moving'] = now()
            print('monitor first velocity',state['last'],flush=True)

    def odom(msg):
        trace_row('odom',f'{msg.twist.twist.linear.x:.6f}',f'{msg.twist.twist.angular.z:.6f}')
        state['odom_stamp'] = now()
        position = msg.pose.pose.position
        state['odom_position'] = (position.x,position.y)
        q = msg.pose.pose.orientation
        yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        previous_yaw = state.get('odom_yaw',yaw)
        state['odom_rotation'] = state.get('odom_rotation',0.)+math.atan2(
            math.sin(yaw-previous_yaw),math.cos(yaw-previous_yaw))
        state['odom_yaw'] = yaw
        if state.get('checking') and any(abs(v) > .001 for v in (
                msg.twist.twist.linear.x, msg.twist.twist.linear.y, msg.twist.twist.angular.z)):
            state['check_motion'] = True

    node.create_subscription(Imu,'/imu/data_raw',imu,qos_profile_sensor_data)
    node.create_subscription(Odometry,'/odom',odom,10)
    fused_pub = node.create_publisher(OccupancyGrid,'/room/fused_map',durable) if depth_memory else None
    bounded_pub = node.create_publisher(OccupancyGrid,'/room/exploration_map',durable) if explore_radius else None
    home = None
    exploration_poses = []
    strip_visited = set()
    collecting_exploration_poses = True
    if explore_radius or use_rtabmap:
        tf_buffer = Buffer()
        tf_listener = TransformListener(tf_buffer,node)
    if depth_only and explore_radius:
        known_clear_pub = node.create_publisher(Bool,'/room/depth_known_clear',1)
        def publish_known_clear():
            grid = state.get('fused_grid')
            vx, wz = state.get('last',(0.,0.))
            clear = False
            if (active and grid is not None and 0. < vx <= .05 and abs(wz)<=.12
                    and now()-state.get('depth_stamp',0)<.55
                    and tf_buffer.can_transform('map','base_footprint',Time())):
                stamped = tf_buffer.lookup_transform('map','base_footprint',Time())
                stamp = stamped.header.stamp.sec + stamped.header.stamp.nanosec/1e9
                age = node.get_clock().now().nanoseconds/1e9-stamp
                p, q = stamped.transform.translation, stamped.transform.rotation
                yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
                clear = -.2 <= age <= .7 and known_forward_corridor(grid,p.x,p.y,yaw)
            if clear != state.get('known_clear',False):
                state['known_clear'] = clear
                print('depth known corridor',clear,f't={now()-started:.3f}',flush=True)
            known_clear_pub.publish(Bool(data=clear))
        node.create_timer(.15,publish_known_clear)
    if explore_radius:
        pose_trace = (folder/'pose_trace.csv').open('w',newline='',buffering=1)
        pose_writer = csv.writer(pose_trace)
        pose_writer.writerow(['t_s','tf_sec','tf_nanosec','x_m','y_m','qx','qy','qz','qw','phase'])
        correction_trace = (folder/'map_odom_trace.csv').open('w',newline='',buffering=1)
        correction_writer = csv.writer(correction_trace)
        correction_writer.writerow(['t_s','tf_sec','tf_nanosec','x_m','y_m','qx','qy','qz','qw','phase'])

        def record_pose(stamped=None):
            if home is None:
                return
            if stamped is None:
                if not tf_buffer.can_transform('map','base_footprint',Time()):
                    return
                stamped = tf_buffer.lookup_transform('map','base_footprint',Time())
            p, q = stamped.transform.translation, stamped.transform.rotation
            stamp = (stamped.header.stamp.sec, stamped.header.stamp.nanosec)
            if stamp <= state.get('last_pose_trace_stamp', (0, 0)):
                return
            state['last_pose_trace_stamp'] = stamp
            if explore_strip is not None and 'strip_yaw' in state:
                if stamp > state.get('strip_stamp', (0, 0)):
                    state['strip_stamp'] = stamp
                    state['strip_updated'] = now()
                state['strip_position'] = (math.cos(state['strip_yaw'])*(p.x-home.pose.position.x)+
                                           math.sin(state['strip_yaw'])*(p.y-home.pose.position.y))
                state['strip_radius_position'] = math.hypot(p.x-home.pose.position.x,p.y-home.pose.position.y)
                cell = (math.floor(p.x/.30),math.floor(p.y/.30))
                if cell not in strip_visited:
                    strip_visited.add(cell)
                    state['strip_progress'] = now()
            pose_writer.writerow([f'{now()-started:.6f}',stamped.header.stamp.sec,
                                  stamped.header.stamp.nanosec,p.x,p.y,q.x,q.y,q.z,q.w,
                                  'exploration' if collecting_exploration_poses else 'return'])
            if tf_buffer.can_transform('map','odom_combined',Time()):
                correction = tf_buffer.lookup_transform('map','odom_combined',Time())
                cp, cq = correction.transform.translation, correction.transform.rotation
                correction_writer.writerow([f'{now()-started:.6f}',correction.header.stamp.sec,
                                            correction.header.stamp.nanosec,cp.x,cp.y,cq.x,cq.y,cq.z,cq.w,
                                            state.get('phase','startup')])
            if collecting_exploration_poses:
                exploration_poses.append((p.x,p.y,q.x,q.y,q.z,q.w))

        node.create_timer(.5,lambda:record_pose())

    def publish_boundary(merged):
        if bounded_pub is None or home is None:
            return
        bounded = OccupancyGrid()
        bounded.header = merged.header
        bounded.info = merged.info
        if explore_strip is None:
            bounded.data = bounded_grid(merged,home.pose.position.x,home.pose.position.y,explore_radius)
        else:
            rear,front,_ = explore_strip
            bounded.data = bounded_strip(merged,home.pose.position.x,home.pose.position.y,
                                         state['strip_yaw'],rear,front,explore_radius if quick_demo else None)
        state['bounded_grid'] = bounded
        bounded_pub.publish(bounded)

    def refresh_exploration_map():
        # Humble explore_lite subscribes with volatile durability and needs
        # a new full map after joining, even if its contents have not changed.
        if bounded_pub is not None and 'bounded_grid' in state:
            bounded_pub.publish(state['bounded_grid'])
        elif fused_pub is not None and 'fused_grid' in state:
            fused_pub.publish(state['fused_grid'])

    if depth_memory or explore_radius:
        node.create_timer(4.,refresh_exploration_map)

    def update_map(key, msg):
        state[key] = msg
        if use_rtabmap:
            if key in ('rtabmap_grid','grid'):
                state['grid'] = msg
            if 'grid' not in state:
                return
            base = state['grid']
            if fused_pub is None:
                publish_boundary(base)
                return
            merged = base
            if 'projection' in state and tf_buffer.can_transform('map','odom_combined',Time()):
                transform = tf_buffer.lookup_transform('map','odom_combined',Time()).transform
                p,q = transform.translation,transform.rotation
                yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
                projection = state['projection']
                correction = (p.x,p.y,yaw)
                previous = state.get('rtab_fusion_inputs')
                if (previous is not None and previous[2]==correction
                        and previous[0].info==base.info and previous[0].data==base.data
                        and previous[1].info==projection.info and previous[1].data==projection.data):
                    return
                x,y,width,height,data = merge_depth_projection(base,projection,(p.x,p.y),yaw)
                merged = OccupancyGrid()
                merged.header = base.header
                merged.info = copy.deepcopy(base.info)
                merged.info.origin.position.x = x
                merged.info.origin.position.y = y
                merged.info.width = width
                merged.info.height = height
                merged.data = data
                state['rtab_fusion_inputs'] = (base,projection,correction)
            state['fused_grid'] = merged
            fused_pub.publish(merged)
            publish_boundary(merged)
            return
        if depth_only and key == 'projection':
            # Pure depth uses the odometry-localized OctoMap projection as
            # the measured navigation map. No partial-scan matching is used.
            state['grid'] = msg
            state['fused_grid'] = msg
            fused_pub.publish(msg)
            publish_boundary(msg)
            return
        if key=='grid' and not depth_memory:
            publish_boundary(msg)
        if fused_pub is None or 'grid' not in state:
            return
        base = state['grid']
        merged = OccupancyGrid()
        # In depth-only mode use measured 3D projection free space as the
        # planning surface; a narrow virtual scan can cover much less area.
        if depth_only and 'projection' in state:
            base, occupied = state['projection'], state['grid']
        else:
            occupied = state.get('projection')
        merged.header = base.header
        merged.info = base.info
        # The projection can legitimately be empty until the camera sees an
        # in-range surface. Start exploration on the measured laser map.
        merged.data = (merge_occupied_grid(base,occupied)
                       if occupied is not None else list(base.data))
        previous = state.get('fused_grid')
        if previous is not None and previous.info == merged.info and previous.data == merged.data:
            return
        state['fused_grid'] = merged
        fused_pub.publish(merged)
        publish_boundary(merged)

    node.create_subscription(OccupancyGrid,'/map',lambda m:update_map('grid',m),durable)
    if use_rtabmap:
        node.create_subscription(OccupancyGrid,'/room/rtabmap_grid',
                                 lambda m:update_map('rtabmap_grid',m),durable)
    if depth_memory:
        node.create_subscription(OccupancyGrid,'/projected_map',lambda m:update_map('projection',m),durable)
    def driver_enabled(msg):
        state.update(enabled=msg.data,heartbeat=now())
        if msg.data and state.get('checking'):
            state['check_enabled'] = True
    health_node.create_subscription(Bool,'/ascend_r550_driver/enabled',driver_enabled,1)
    health_node.create_subscription(String,'/ascend_r550_driver/stop_reason',
                             lambda m:state.update(stop_reason=m.data,reason_stamp=now()),1)
    node.create_subscription(Twist,SAFE,output,1)
    def explore_status(message):
        state['status'] = message.status
        state['status_revision'] = state.get('status_revision',0)+1

    if not quick_demo:
        node.create_subscription(ExploreStatus,'/explore/status',explore_status,durable)
    if rgbd:
        depth_health = (folder/'depth_health.csv').open('w',newline='',buffering=1)
        depth_writer = csv.writer(depth_health)
        depth_writer.writerow(['t_s','source_age_s','transport_valid','valid_points','sampled_points'])
        def depth(msg):
            received = now()
            ros_ns = health_node.get_clock().now().nanoseconds
            source_ns = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
            checked = valid_depth_cloud(msg, ros_ns,
                                        state.get('depth_source_stamp', 0),optical_frame)
            depth_writer.writerow([f'{received-started:.3f}',f'{(ros_ns-source_ns)/1e9:.3f}',
                                   int(checked is not None),
                                   checked[2] if checked else '',checked[3] if checked else ''])
            if checked is not None:
                stamp, age, valid, samples = checked
                state['depth_frames'] = state.get('depth_frames',0)+1
                if valid:
                    state['depth_nonempty'] = state.get('depth_nonempty',0)+1
                if received-state.get('depth_stamp',0)>=.7:
                    state['depth_stable_since'] = received
                state.update(depth_source_stamp=stamp, depth_stamp=received-age)
        health_node.create_subscription(PointCloud2,'/room/depth_navigation',
                                 depth,latest_sensor)
    if rgbd or perception_3d:
        from octomap_msgs.msg import Octomap
        def octomap_received(msg):
            state.update(octomap_bytes=len(msg.data), octomap_stamp=now())
        node.create_subscription(Octomap,'/octomap_binary',
                                 octomap_received,durable)
    nav = ActionClient(node,NavigateToPose,'/navigate_to_pose')
    successful_goals = set()
    failed_goals = set()
    if explore_radius or not live:
        def navigation_status(message):
            state['navigation_busy'] = any(s.status in (GoalStatus.STATUS_ACCEPTED,
                GoalStatus.STATUS_EXECUTING,GoalStatus.STATUS_CANCELING) for s in message.status_list)
            successful_goals.update(bytes(s.goal_info.goal_id.uuid) for s in message.status_list
                                    if s.status==GoalStatus.STATUS_SUCCEEDED)
            failed_goals.update(bytes(s.goal_info.goal_id.uuid) for s in message.status_list
                                if s.status==GoalStatus.STATUS_ABORTED)
        node.create_subscription(GoalStatusArray,'/navigate_to_pose/_action/status',navigation_status,durable)
    health_thread = threading.Thread(target=health_executor.spin,daemon=True)
    health_thread.start()
    def start(name,exe,*args):
        # Reserve one CPU for serial I/O and the driver's DDS threads. All
        # other work shares the remaining CPUs; moving feedback never waits
        # behind a scan match or point cloud callback on the reserved core.
        if len(cores) >= 3 and not check_shared_cpu:
            # Keep serial I/O on its designated core, but let lightweight
            # sensor acquisition use that core instead of overloading Nav2.
            core = cores[-1:] if name in ('driver','laser','depth_camera','depth_throttle','depth_scan') else cores[:-1]
        else:
            core = cores
        with (folder/(name+'.log')).open('x') as log:
            overlay = {'laser': ATLAS.parent, 'depth_camera': CASE/'ros2/astra_ws/install'}.get(name)
            prefix = ['bash','-ec','source "$1/setup.bash"; shift; exec "$@"',name,str(overlay)] if overlay else []
            if low_rate_rgbd and name in ('depth_camera','semantic_bridge','semantic_color_throttle','semantic_depth_throttle'):
                prefix = ['env','CYCLONEDDS_URI=file://'+str(CFG/'cyclonedds_rgbd.xml'),*prefix]
            if name == 'rtabmap':
                prefix = ['env',
                    'AMENT_PREFIX_PATH='+str(RTABMAP_PREFIX)+':'+os.environ.get('AMENT_PREFIX_PATH',''),
                    'LD_LIBRARY_PATH='+':'.join(map(str,(RTABMAP_PREFIX/'lib',
                        RTABMAP_PREFIX/'lib/aarch64-linux-gnu',
                        RTABMAP_ROOT/'usr/lib/aarch64-linux-gnu')))+':'+os.environ.get('LD_LIBRARY_PATH','')]
            if name == 'collision_monitor' and directional_escape:
                prefix = ['env',
                    'AMENT_PREFIX_PATH='+str(COLLISION_ESCAPE)+':'+os.environ.get('AMENT_PREFIX_PATH',''),
                    'LD_LIBRARY_PATH='+str(COLLISION_ESCAPE/'lib')+':'+os.environ.get('LD_LIBRARY_PATH','')]
            priority = ['nice','-n','10'] if name.startswith('octomap') else []
            if name in ('planner_server','explore_lite'):
                priority = ['nice','-n','3']
            if low_rate_rgbd and name == 'depth_camera':
                # The acquisition component shares the serial I/O core.
                # Prefer driver and laser callbacks during contention.
                priority = ['nice','-n','3']
            if name == 'rtabmap':
                priority = ['nice','-n','5']
            if name in ('semantic_worker','semantic_bridge','semantic_color_throttle','semantic_depth_throttle'):
                # Keep perception below control-loop priority while avoiding
                # complete starvation on the two shared navigation cores.
                priority = ['nice','-n','5']
            cli_tool = name.startswith(('fixed_', 'semantic_')) or name in ('depth_camera','depth_throttle','depth_scan','octomap_throttle','slam_scan_throttle')
            children[name] = sp.Popen(['setpriv','--pdeathsig','SIGINT','taskset','-c',','.join(map(str,core)),*priority,*prefix,str(exe),
                                       *([] if cli_tool else ['--ros-args']),*map(str,args)],stdout=log,stderr=sp.STDOUT,
                                      start_new_session=(name=='depth_camera'),cwd=CASE if name.startswith('semantic_') else None)
    def server(package,name,*args):
        fusion = ['--params-file',CFG/'rgbd.yaml'] if rgbd and name in ('planner_server','controller_server','collision_monitor') else []
        if depth_memory and name in ('planner_server','controller_server'):
            fusion.extend(['--params-file',CFG/'depth_memory.yaml'])
        if explore_radius and name=='planner_server':
            fusion.extend(['--params-file',CFG/'bounded_exploration.yaml'])
        if depth_only:
            fusion.extend(['--params-file',CFG/'depth_only.yaml'])
        executable = ROS/package/name
        if name == 'collision_monitor' and directional_escape:
            executable = COLLISION_ESCAPE/'lib'/package/name
            require(executable.is_file(),'run prepare_collision_escape.sh before fusion navigation')
            print('Directional reverse collision monitor:',executable,flush=True)
        start(name,executable,'--params-file',CFG/'nav.yaml',*args,'--params-file',CFG/'room.yaml',*fusion)
    def check_boundary():
        if explore_strip is not None:
            current = now()
            update_age = current-state.get('strip_updated', -math.inf)
            if update_age >= 1. and current-state.get('strip_refresh_attempt', -math.inf) >= .2:
                # A timer callback can wait behind other ROS callbacks. Check
                # the TF buffer directly before declaring an overdue pose.
                state['strip_refresh_attempt'] = current
                record_pose()
                update_age = now()-state.get('strip_updated', -math.inf)
            stamp = state.get('strip_stamp', (0, 0))
            check_strip_pose(state.get('strip_position'), state.get('strip_radius_position'),
                             boundary_pose_age(node.get_clock().now().nanoseconds,stamp,update_age), explore_strip,
                             explore_radius if quick_demo else None)

    def geometry_fresh():
        if board_semantic:
            return state.get('octomap_bytes',0)>0 and now()-state.get('octomap_stamp',0)<8.
        if not desktop_mesh_hz:
            return True
        capture = folder/'mesh_capture.jsonl'
        if not capture.is_file():
            return False
        info = capture.stat()
        return info.st_size > 0 and 0 <= time.time()-info.st_mtime < 45.

    def spin(seconds,done=lambda:False):
        until = now()+seconds
        while now()<until and not done():
            require(not (folder/'STOP').exists(),'operator stop')
            for name,proc in children.items():
                require(proc.poll() is None,name+' exited')
            executor.spin_once(timeout_sec=.02)
            if active:
                check_boundary()
                if not state.get('enabled'):
                    raise DriverDisabled('driver reported disabled: '+state.get('stop_reason','unknown'))
                require(now()-state['heartbeat']<1.,'driver status heartbeat overdue')
                if rgbd:
                    # Collision Monitor already stops on stale sensor data.
                    # Escalate to task cancellation only for sustained outages.
                    if now()-state.get('depth_stamp',0)>=DEPTH_SUPERVISOR_TIMEOUT:
                        raise DepthUnavailable('depth cloud timeout')
            if state.get('checking'):
                require(not state.get('check_enabled') and state.get('enabled') is False
                        and now()-state.get('heartbeat',0)<1.,
                        'disabled-motion driver status lost or enabled')
                require(not state.get('check_motion'), 'chassis moved during disabled-motion check')
                require(now()-state.get('odom_stamp',0)<1., 'disabled-motion odometry timeout')
    def call(path,cls,request):
        client = node.create_client(cls,path)
        try:
            # Simultaneous lifecycle node startup can exceed five seconds on 8T.
            # This only extends discovery; service execution and motion limits are unchanged.
            require(client.wait_for_service(timeout_sec=20.),path+' unavailable')
            future = client.call_async(request)
            spin(35.,future.done)
            require(future.done() and future.result().success,path+' failed')
        finally:
            node.destroy_client(client)
    def resume_exploration():
        revision = state['status_revision']
        resume_pub.publish(Bool(data=True))
        def acknowledged():
            return (state['status_revision']>revision
                    and state['status'] in (ExploreStatus.EXPLORATION_IN_PROGRESS,
                                            ExploreStatus.EXPLORATION_COMPLETE))
        spin(8.,acknowledged)
        require(acknowledged(),'exploration resume not acknowledged')
    def activate(name):
        for step in (1,3):
            request = ChangeState.Request()
            request.transition.id = step
            call('/'+name+'/change_state',ChangeState,request)
        activated.append(name)
        print('active',name,flush=True)

    def shutdown_navigation():
        # The motor is already stopped. End lifecycle work before destroying
        # the ROS context, while map and sensor publishers still exist.
        for name in reversed(activated):
            if children[name].poll() is not None:
                continue
            client = node.create_client(ChangeState,'/'+name+'/change_state')
            try:
                require(client.wait_for_service(timeout_sec=2.),'lifecycle unavailable')
                for step in (4,2):
                    request = ChangeState.Request()
                    request.transition.id = step
                    future = client.call_async(request)
                    until = now()+8.
                    while not future.done() and now()<until:
                        executor.spin_once(timeout_sec=.05)
                    require(future.done() and future.result().success,
                            f'lifecycle transition {step} failed')
                print('navigation lifecycle cleaned',name,flush=True)
            except Exception as error:
                cleanup_errors['lifecycle_'+name] = repr(error)
                print('navigation lifecycle cleanup error',name,repr(error),flush=True)
            finally:
                node.destroy_client(client)
    cleanup_errors = {}
    stopped = set()
    def stop(name):
        child = children.get(name)
        if child is None or name in stopped:
            return
        stopped.add(name)
        signals_sent = set()
        if child.poll() is None:
            if name.endswith('_throttle'):
                # Humble topic_tools/throttle can abort while handling SIGINT
                # after rclcpp has already invalidated its context. These
                # processes hold no state or hardware; stop them directly.
                child.kill()
                signals_sent.add(signal.SIGKILL)
                child.wait(timeout=4.)
            else:
                child.send_signal(signal.SIGINT)
                signals_sent.add(signal.SIGINT)
                try:
                    child.wait(timeout=4.)
                except sp.TimeoutExpired:
                    child.terminate()
                    signals_sent.add(signal.SIGTERM)
                    try:
                        child.wait(timeout=4.)
                    except sp.TimeoutExpired:
                        child.kill()
                        signals_sent.add(signal.SIGKILL)
                        child.wait(timeout=4.)
        # ros2 launch can exit from the signal used during intentional
        # shutdown. Do not turn that expected return code into a failed
        # cleanup; crashes (for example SIGSEGV) remain failures.
        expected = {0, None, *(-int(sig) for sig in signals_sent)}
        if child.returncode not in expected:
            cleanup_errors[name] = child.returncode
            print('cleanup exit', name, child.returncode, file=sys.stderr, flush=True)
        elif child.returncode not in (0, None):
            print('cleanup signaled', name, child.returncode, flush=True)
        if name=='depth_camera':
            # The launcher can exit before its camera component has released USB.
            # This process group is dedicated to this session's camera launch.
            try:
                os.killpg(child.pid,signal.SIGTERM)
                deadline = now()+4.
                while now()<deadline:
                    try:
                        os.killpg(child.pid,0)
                    except ProcessLookupError:
                        break
                    time.sleep(.1)
                else:
                    os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    signal.signal(signal.SIGINT,interrupt)
    if live and explore_radius:
        (folder/'BOUNDED').touch()
    (folder/'RUNNING').write_text(str(os.getpid()))
    try:
        if not depth_only:
            start('laser',ATLAS/'lib/lslidar_driver/lslidar_driver_node',
                  '-r','__ns:=/x10','-r','__node:=lslidar_driver_node','--params-file',
                  CFG/'lidar_m10p_top.yaml')
        for frame in ('base_link','gyro_link') if depth_only else ('laser','base_link','gyro_link'):
            start('fixed_'+frame,ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','base_footprint','--child-frame-id',frame,
                  '--x','.121' if frame=='laser' else '0','--z','.22' if frame=='laser' else '0',
                  '--ros-args','-r','__node:=fixed_'+frame)
        if rgbd or perception_rgbd:
            start('fixed_camera_link',ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','base_footprint','--child-frame-id','camera_link',
                  '--x','.205','--z','.15','--ros-args','-r','__node:=fixed_camera_link')
            start('depth_camera',Path('/opt/ros/humble/bin/ros2'),
                  'launch',CASE/'ros2/astra_preview/preview.launch.py',
                  f'enable_color:={str(rgb_preview or aligned).lower()}','publish_previews:=false',
                  *([f'color_width:={depth_width}',f'color_height:={depth_width * 3 // 4}',
                     'depth_align:=true','color_depth_sync:=true'] if aligned else []),
                  *(['publish_rgb_preview:=true'] if rgb_preview and not low_rate_rgbd else []),
                  *(['color_publish_stride:=10','depth_publish_stride:=5'] if low_rate_rgbd else []),
                  f'depth_fps:={depth_fps}',
                  *(['rgb_preview_hz:=0.5' if perception_rgbd else 'rgb_preview_hz:=1.0'] if rgb_preview and aligned else []),
                  *(['pointcloud_preview:=false'] if perception_rgbd and not perception_3d else []),
                  f'depth_width:={depth_width}',f'depth_height:={depth_width * 3 // 4}',
                  f'pointcloud_decimation:={depth_width // 80}',
                  *(['pointcloud_topic:=/room/depth_navigation'] if rgbd and low_rate_rgbd else []),
                  *(['publish_depth_preview:=true',f'depth_preview_hz:={hd_depth_hz}']
                    if hybrid_3d else []))
            if rgbd:
                if not low_rate_rgbd:
                    start('depth_throttle',ROS/'topic_tools/throttle',
                          'messages','/camera/preview/depth/points','5.0','/room/depth_navigation')
                spin(25.,lambda:'depth_stamp' in state)
                require(now()-state.get('depth_stamp',0)<1.,'depth cloud unavailable')
        if depth_only:
            start('fixed_depth_scan',ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','camera_color_frame' if aligned else 'base_footprint',
                  '--child-frame-id','depth_scan',
                  *([] if aligned else ['--x','.205','--z','.15']),
                  '--ros-args','-r','__node:=fixed_depth_scan')
            start('depth_scan',Path('/usr/bin/python3'),HERE/'depth_scan.py',
                  '--optical-frame',optical_frame,'--diagnostics',folder/'depth_visibility.csv',
                  '--input-topic','/room/depth_navigation','--hz','10')
        start('driver',DRIVER,'-p','port:='+PORT,'-p','calibration_axis:=room',
              *(['-p','depth_only:=true','-r','scan:=/room/depth_visibility']
                if depth_only else []),*(['-p','recovery_spin_enabled:=true'] if rgbd and not depth_only else []),
              '-r','cmd_vel:='+SAFE)
        def stationary_gyro():
            return len(gyro)>=60 and max(map(abs,gyro[-60:]))<.04
        spin(10.,stationary_gyro)
        require(stationary_gyro(),'IMU not stationary')
        bias = statistics.mean(gyro[-60:])
        require(abs(bias)<.01,'IMU bias')
        server('robot_localization','ekf_node','-r','__node:=ekf_filter_node',
               '-r','odometry/filtered:=/odom_combined')
        if use_rtabmap:
            executable = RTABMAP_PREFIX/'lib/rtabmap_slam/rtabmap'
            require(executable.is_file(),'RTAB-Map overlay missing; run prepare_rtabmap.sh')
            mode_params = ['--params-file',CFG/('rtabmap_depth.yaml' if depth_only else
                                               'rtabmap_fusion.yaml' if rgbd else 'rtabmap_lidar.yaml')]
            grid_topic = '/room/rtabmap_grid' if depth_memory else '/map'
            start('rtabmap',executable,'--params-file',CFG/'rtabmap.yaml',*mode_params,
                  '-p','database_path:='+str(folder/'rtabmap.db'),
                  '-r','rgb/image:=/camera/color/image_raw',
                  '-r','depth/image:=/camera/depth/image_raw',
                  '-r','rgb/camera_info:=/camera/color/camera_info',
                  '-r','scan:=/scan','-r','grid_map:='+grid_topic,
                  '-r','map:='+grid_topic,
                  '-r','octomap_binary:=/room/rtabmap_octomap_binary',
                  '-r','octomap_full:=/room/rtabmap_octomap_full',
                  '-r','octomap_grid:=/room/rtabmap_octomap_grid')
            spin(30.,lambda:'grid' in state)
            require('grid' in state,'RTAB-Map grid unavailable')
        elif depth_only:
            start('fixed_depth_map',ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','map','--child-frame-id','odom_combined',
                  '--ros-args','-r','__node:=fixed_depth_map')
        elif rgbd or explore_radius:
            # SLAM only needs keyframe-rate scans at walking speed. Collision
            # monitoring and the obstacle layers continue to use raw /scan.
            start('slam_scan_throttle',ROS/'topic_tools/throttle',
                  'messages','/scan','5.0','/room/slam_scan')
            server('slam_toolbox','async_slam_toolbox_node','-r','/scan:=/room/slam_scan')
        else:
            server('slam_toolbox','async_slam_toolbox_node')
        if not depth_only:
            spin(12.,lambda:'grid' in state)
            require('grid' in state,'map unavailable')
        if (rgbd and (not desktop_mesh_hz or depth_memory)) or perception_3d:
            start('octomap_throttle',ROS/'topic_tools/throttle',
                  'messages','/room/depth_navigation' if rgbd else '/camera/preview/depth/points',
                  str(octomap_hz) if octomap_hz is not None else ('0.5' if board_semantic else '0.25' if perception_3d else '0.5' if use_rtabmap and depth_only else '0.25' if use_rtabmap else '1.0' if depth_only else '0.5' if depth_memory else '4.0'),
                  '/room/octomap_points')
            projection = ['-p','occupancy_min_z:=0.05','-p','occupancy_max_z:=1.0'] if depth_memory else []
            start('octomap_server',ROS/'octomap_server/octomap_server_node',
                  '-p','frame_id:=odom_combined' if use_rtabmap else 'frame_id:=map',
                  '-p',f'resolution:={octomap_resolution}',
                  '-p','sensor_model.max_range:=2.0',*projection,
                  '-r','cloud_in:=/room/octomap_points')
            spin(15. if perception_3d else 8.,lambda:state.get('octomap_bytes',0)>0)
            if not state.get('octomap_bytes',0):
                require(not perception_3d,'independent 3D occupancy map unavailable')
                print('octomap waiting for in-range depth returns; laser map active',flush=True)
            if depth_memory:
                spin(15.,lambda:'fused_grid' in state)
                require('fused_grid' in state,'fused occupancy map unavailable')
            print('octomap started',f'resolution={octomap_resolution}',flush=True)
            if hybrid_3d:
                print('hybrid3d active',f'depth={depth_width}x{depth_width * 3 // 4}',
                      f'compressed_hz={hd_depth_hz}',flush=True)
        def start_semantic_perception():
            if not semantic_model:
                return
            rate = semantic_hz if semantic_hz is not None else (1. if semantic_mode == 'radar' else .5)
            socket = folder/(semantic_mode+'.sock')
            start('semantic_worker',Path('/bin/bash'),'-ec',
                  'source /usr/local/miniconda3/etc/profile.d/conda.sh; conda activate ascend; '
                  'export PYTHONNOUSERSITE=1; source /usr/local/Ascend/ascend-toolkit/set_env.sh; '
                  'exec python -Bu "$@"','semantic',CASE/'vision/semantic_static_worker.py',
                  '--model',semantic_model,'--socket',socket.relative_to(CASE))
            spin(60.,socket.is_socket)
            require(socket.is_socket(),'semantic model worker not ready')
            bridge_topics = []
            if throttle_rgbd:
                start('semantic_color_throttle',ROS/'topic_tools/throttle','messages',
                      '/camera/color/image_raw','5.0','/perception/input/color')
                start('semantic_depth_throttle',ROS/'topic_tools/throttle','messages',
                      '/camera/depth/image_raw','10.0','/perception/input/depth')
                bridge_topics = ['--color-topic','/perception/input/color',
                                 '--depth-topic','/perception/input/depth']
            start('semantic_bridge',Path('/usr/bin/python3'),'-Bu',HERE/'semantic_static_bridge.py',
                  '--session',folder,'--socket-dir',folder.relative_to(CASE),'--model',semantic_model,'--mobile',
                  *(['--accumulate-semantic'] if (perception_3d or board_semantic) and semantic_mode == 'rgbd' else []),
                  *(['--accumulate-surface', '--surface-hz', '.25'] if perception_3d else ['--surface-hz', str(desktop_mesh_hz)]),
                  *(['--mesh-only'] if desktop_mesh_hz else []),
                  *(['--no-http'] if low_rate_rgbd else []),
                  *(['--semantic-navigation'] if semantic_navigation else []),
                  *bridge_topics,
                  '--rgbd-hz',rate if semantic_mode == 'rgbd' else 0.,
                  '--radar-hz',rate if semantic_mode == 'radar' else 0.)
            (folder/'semantic_worker.pid').write_text(str(children['semantic_worker'].pid))
            (folder/'semantic_bridge.pid').write_text(str(children['semantic_bridge'].pid))
            print('semantic model',semantic_model,'requested hz',rate,flush=True)
        if explore_radius:
            spin(10.,lambda:tf_buffer.can_transform('map','base_footprint',Time()))
            transform = tf_buffer.lookup_transform('map','base_footprint',Time()).transform
            home = PoseStamped()
            home.header.frame_id = 'map'
            home.pose.position.x = transform.translation.x
            home.pose.position.y = transform.translation.y
            home.pose.orientation = transform.rotation
            # Record the starting heading in the continuous wheel/IMU EKF
            # frame. SLAM loop corrections can rotate map relative to odom.
            home_odom_orientation = tf_buffer.lookup_transform(
                'odom_combined','base_footprint',Time()).transform.rotation
            if explore_strip is not None:
                q = home.pose.orientation
                state['strip_yaw'] = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))+math.radians(explore_strip[2])
            publish_boundary(state['fused_grid'] if depth_memory else state['grid'])
            print('exploration center',home.pose.position.x,home.pose.position.y,'radius',explore_radius,flush=True)
            if explore_strip is not None:
                print('exploration strip rear/front/yaw',*explore_strip,flush=True)
        params = ['-r','/nav_scan:=/scan','--params-file',CFG/'diff_straight.yaml',
                  '--params-file',CFG/'lite_planner.yaml','--params-file',CFG/'track.yaml']
        server('nav2_planner','planner_server',*params)
        server('nav2_controller','controller_server',*params,'-r','cmd_vel:=/room/nav_vel')
        server('nav2_behaviors','behavior_server','-r','cmd_vel:=/room/nav_vel')
        server('nav2_velocity_smoother','velocity_smoother','-r','cmd_vel:=/room/nav_vel',
               '-r','cmd_vel_smoothed:=/room/smoothed')
        server('nav2_collision_monitor','collision_monitor')
        bt_xml = CFG/('depth_room.xml' if depth_only else 'fusion_room.xml' if rgbd else 'room.xml')
        server('nav2_bt_navigator','bt_navigator','-p','default_nav_to_pose_bt_xml:='+str(bt_xml),
               '-p','default_nav_through_poses_bt_xml:='+str(bt_xml))
        for name in ('planner_server','controller_server','behavior_server','velocity_smoother',
                     'collision_monitor','bt_navigator'):
            activate(name)
        spin(2.)
        require(nav.wait_for_server(timeout_sec=5.),'NavigateToPose missing')
        if rgbd:
            subscribers = {e.node_name for e in node.get_subscriptions_info_by_topic('/room/depth_navigation')}
            require({'collision_monitor','local_costmap','global_costmap'} <= subscribers,
                    'depth obstacle subscribers missing')
            require(now()-state.get('depth_stamp',0)<1.,'depth cloud overdue')
            if not live:
                spin(15.)
        # Humble TimedBehavior creates a publisher for each plugin, including Wait.
        behavior_publishers = ['behavior_server']*(3 if depth_only else 4)
        for topic,sources,sink in [('/room/nav_vel',['controller_server',*behavior_publishers],'velocity_smoother'),
                                   ('/room/smoothed',['velocity_smoother'],'collision_monitor'),
                                   (SAFE,['collision_monitor'],'ascend_r550_driver')]:
            pubs = [e.node_name for e in node.get_publishers_info_by_topic(topic)]
            subs = [e.node_name for e in node.get_subscriptions_info_by_topic(topic)]
            print(topic,pubs,subs,flush=True)
            require(sorted(pubs)==sorted(sources) and sink in subs,'unexpected velocity graph')
        # Start NPU and RGB-D serialization only after navigation discovery
        # and lifecycle activation. The motor is still disabled, and the
        # ordinary pre-enable geometry/zero-speed checks follow below.
        start_semantic_perception()
        explore_topic = '/room/exploration_map' if explore_radius else '/room/fused_map'
        explore_params = ['-p','costmap_topic:='+explore_topic,
                          '-p','costmap_updates_topic:='+explore_topic+'_updates'] if depth_memory or explore_radius else []
        if depth_only:
            explore_params.extend(['-p','min_frontier_size:=0.35'])
        if not live or (explore_radius and not quick_demo):
            resume_pub = node.create_publisher(Bool,'/explore/resume',1)
        if live and explore_radius and not quick_demo:
            # Discover the explorer and its action connections with the motor
            # disabled. Use explore_lite's own pause/resume interface to avoid
            # startup DDS contention after the driver has been armed.
            start('explore_lite',EXPLORER,'--params-file',CFG/'explore_lite.yaml',*explore_params)
            spin(30.,lambda:resume_pub.get_subscription_count()==1 and 'status' in state)
            require(resume_pub.get_subscription_count()==1 and 'status' in state,'explore startup unavailable')
            if state['status']!='exploration_paused':
                resume_pub.publish(Bool(data=False))
            spin(15.,lambda:state.get('status')=='exploration_paused' and not state.get('navigation_busy',False))
            require(state.get('status')=='exploration_paused' and not state.get('navigation_busy',False),'explore startup cancellation failed')
        # Send a neutral handshake upstream of the collision monitor before
        # exploration starts. The monitor remains the sole driver publisher.
        zero = node.create_publisher(Twist,'/room/smoothed',1)
        spin(3.,lambda:zero.get_subscription_count()==1)
        require(zero.get_subscription_count()==1,'monitor missing')
        if live and explore_radius:
            # Verify an explicit neutral command before enabling. A paused
            # explorer may never have issued a command at all.
            for _ in range(5):
                zero.publish(Twist())
                spin(.035)
            spin(5.,lambda:state.get('last')==(0.,0.))
            require(state.get('last')==(0.,0.),'paused navigation did not output neutral')
        if live and semantic_geometry:
            spin(30., geometry_fresh)
            require(geometry_fresh(), '3D geometry unavailable before enable')
        if live and explore_strip is not None:
            record_pose()
            check_boundary()
        if live:
            require(not (folder/'STOP').exists(), 'operator stop')
            require(not (folder/'RETURN').exists(), 'return requested before departure')
            call('/ascend_r550_driver/select_navigation',Trigger,Trigger.Request())
            call('/ascend_r550_driver/enable',SetBool,SetBool.Request(data=True))
        revision = state.get('cmd_revision',0)
        deadline = now()+3.
        while now()<deadline:
            zero.publish(Twist())
            spin(.05)
            if state.get('cmd_revision',0)>revision and state.get('last')==(0.,0.):
                break
        spin(.4)
        require(state.get('cmd_revision',0)>revision and state.get('last')==(0.,0.)
                and state.get('enabled')==live,'neutral handshake failed')
        active = live
        recoveries = 0
        total_recoveries = 0
        recovery_position = None
        recovery_heading = None

        def begin_recovery(error):
            nonlocal active, recoveries
            active = False
            position = state.get('odom_position')
            if (position is not None and recovery_position is not None
                    and math.dist(position,recovery_position)>=.5):
                recoveries = 0
            if (rgbd and recovery_heading is not None
                    and abs(state.get('odom_rotation',0.)-recovery_heading)>=.8):
                recoveries = 0
            if isinstance(error, DepthUnavailable) and state.get('enabled'):
                call('/ascend_r550_driver/hold_navigation',Trigger,Trigger.Request())
            spin(2.,lambda: state.get('enabled') is False and
                 state.get('stop_reason') not in (None,'enabled') and
                 now()-state.get('reason_stamp',0)<.5)
            reason = state.get('stop_reason')
            require(state.get('enabled') is False and
                    now()-state.get('reason_stamp',0)<.5 and
                    recovery_allowed(reason,recoveries,total_recoveries),
                    'unrecoverable driver fault: '+str(reason))
            print('driver protection detected',reason,recoveries+1,flush=True)
            if voice:
                voice.say('recover',urgent=True)

        def finish_recovery():
            nonlocal active, recoveries, total_recoveries, recovery_position, recovery_heading
            # The driver checks stationarity, feedback, voltage, scan and fault
            # eligibility atomically. Manual disable revokes the permission.
            deadline = now()+12.
            recovered = False
            while now()<deadline:
                spin(.25)
                require(recovery_allowed(state.get('stop_reason'),recoveries,total_recoveries),
                        'driver recovery revoked')
                if rgbd and (now()-state.get('depth_stamp',0)>=.5 or
                             now()-state.get('depth_stable_since',now())<DEPTH_RECOVERY_STABLE_SECONDS):
                    continue
                zero.publish(Twist())
                check_boundary()
                try:
                    call('/ascend_r550_driver/recover_navigation',Trigger,Trigger.Request())
                    recovered = True
                    break
                except RuntimeError as error:
                    if str(error)!='/ascend_r550_driver/recover_navigation failed':
                        raise
            require(recovered,'driver recovery timed out')
            for _ in range(5):
                zero.publish(Twist())
                spin(.035)
            spin(3.,lambda:state.get('enabled') is True and state.get('last')==(0.,0.))
            require(state.get('enabled') is True and state.get('last')==(0.,0.),
                    'recovery neutral handshake failed')
            recoveries += 1
            total_recoveries += 1
            recovery_position = state.get('odom_position')
            recovery_heading = state.get('odom_rotation')
            active = True
            print('driver protection resumed',recoveries,total_recoveries,flush=True)

        if not live:
            state.pop('moving', None)
            state['checking'] = True
        def return_requested():
            return (folder/'RETURN').exists()

        if live and (depth_only or semantic_geometry) and explore_radius and not return_requested():
            state['phase'] = 'observation'
            if semantic_geometry:
                call('/ascend_r550_driver/align_heading',SetBool,SetBool.Request(data=True))
            # A forward-facing camera needs several headings to seed the map.
            # Nav2 Spin and the collision monitor remain responsible for motion.
            scanner = ActionClient(node,Spin,'/spin')
            require(scanner.wait_for_server(timeout_sec=5.),'depth observation spin unavailable')
            start_heading = state.get('odom_rotation',0.)
            observation_angle = math.pi/2 if quick_demo else 2*math.pi
            observation_deadline = now()+(45. if quick_demo else 180.)
            while now()<observation_deadline and not return_requested():
                remaining = observation_angle-(state.get('odom_rotation',0.)-start_heading)
                if remaining < .15:
                    break
                goal = Spin.Goal()
                goal.target_yaw = float(min(math.pi/2,remaining))
                goal.time_allowance.sec = 35
                accepted = scanner.send_goal_async(goal)
                result = None
                try:
                    spin(10.,accepted.done)
                    require(accepted.done() and accepted.result().accepted,'depth observation spin rejected')
                    result = accepted.result().get_result_async()
                    spin(40.,lambda: result.done() or return_requested() or
                         (quick_demo and state.get('odom_rotation',0.)-start_heading>=observation_angle-.12))
                    if not result.done():
                        cancelled = accepted.result().cancel_goal_async()
                        spin(8.,cancelled.done)
                        spin(10.,result.done)
                        require(result.done(),'depth observation action did not stop')
                    if result.result().status!=GoalStatus.STATUS_SUCCEEDED:
                        print('depth observation spin incomplete',result.result().status,flush=True)
                        break
                    if desktop_mesh_hz:
                        # Let the desktop integrate several synchronized RGB-D
                        # observations at this heading before the next turn.
                        spin(3.,return_requested)
                    elif use_rtabmap:
                        # Integrate a stationary RGB-D keyframe at each heading.
                        spin(1.5)
                except DriverDisabled as error:
                    begin_recovery(error)
                    spin(10.,accepted.done)
                    require(accepted.done(),'depth observation acceptance unknown')
                    if accepted.result().accepted:
                        result = result or accepted.result().get_result_async()
                        if not result.done():
                            cancelled = accepted.result().cancel_goal_async()
                            spin(8.,cancelled.done)
                            spin(10.,result.done)
                        require(result.done(),'depth observation cancellation failed')
                    finish_recovery()
            print('depth observation angle',state.get('odom_rotation',0.)-start_heading,flush=True)
            scanner.destroy()
            if semantic_geometry:
                call('/ascend_r550_driver/align_heading',SetBool,SetBool.Request(data=False))
        reached_viewpoints = 0
        if live and explore_strip is not None and semantic_geometry:
            # The laser may already know the room before RGB-D has viewed it.
            # Visit separated, measured-free viewpoints before frontier exploration.
            viewpoints = strip_viewpoints(state['bounded_grid'],home.pose.position.x,home.pose.position.y,
                                           state['strip_yaw'],explore_strip[1],quick=quick_demo)
            print('strip observation viewpoints',viewpoints,flush=True)
            for x,y in viewpoints:
                if return_requested():
                    break
                if not geometry_fresh():
                    print('RGB-D geometry stopped; skipping remaining observation goals',flush=True)
                    break
                state['phase'] = 'observation'
                goal = NavigateToPose.Goal()
                goal.pose.header.frame_id = 'map'
                goal.pose.header.stamp = node.get_clock().now().to_msg()
                goal.pose.pose.position.x,goal.pose.pose.position.y = x,y
                goal.pose.pose.orientation = home.pose.orientation
                accepted = nav.send_goal_async(goal)
                result = None
                try:
                    spin(15.,accepted.done)
                    require(accepted.done(),'observation goal acceptance unknown')
                    if not accepted.result().accepted:
                        continue
                    result = accepted.result().get_result_async()
                    spin(60. if quick_demo else 90.,
                         lambda: result.done() or return_requested() or not geometry_fresh())
                except DriverDisabled as error:
                    begin_recovery(error)
                    spin(15.,accepted.done)
                    require(accepted.done(),'observation goal acceptance unknown')
                if accepted.result().accepted:
                    result = result or accepted.result().get_result_async()
                    if not result.done():
                        cancelled = accepted.result().cancel_goal_async()
                        spin(8.,cancelled.done)
                        spin(15.,result.done)
                        require(result.done(),'observation goal cancellation failed')
                    reached = result.result().status==GoalStatus.STATUS_SUCCEEDED
                    if reached:
                        reached_viewpoints += 1
                    print('strip observation goal',x,y,'reached',reached,flush=True)
                    if reached and active:
                        spin(4.,return_requested)
                if not active:
                    finish_recovery()
        direct_return = quick_demo or (live and explore_radius and return_requested())
        if live and explore_radius and not direct_return:
            resume_exploration()
        elif not live or not explore_radius:
            start('explore_lite',EXPLORER,'--params-file',CFG/'explore_lite.yaml',*explore_params)
        last_save = now()
        if explore_strip is not None:
            state['strip_progress'] = last_save
        if not direct_return:
            state['phase'] = 'exploration'
            print('exploration', 'live' if live else 'disabled',flush=True)
        if voice and live and not direct_return:
            voice.say('explore')
        goal_limit_reached = bool(direct_return)
        pause_requested_at = None
        progress_position = state.get('odom_position')
        progress_at = now()
        failed_at_progress = len(failed_goals)
        observed_failed = len(failed_goals)
        while not direct_return:
            try:
                spin(.1)
            except DriverDisabled as error:
                if not (live and explore_radius):
                    raise
                begin_recovery(error)
                if state.get('status')=='exploration_paused' and not goal_limit_reached:
                    break
                revision = state.get('status_revision',0)
                resume_pub.publish(Bool(data=False))
                spin(8.,lambda:state.get('status_revision',0)>revision
                     and state.get('status')=='exploration_paused'
                     and not state.get('navigation_busy',False))
                require(state.get('status_revision',0)>revision and
                        state.get('status')=='exploration_paused' and
                        not state.get('navigation_busy',False),'exploration pause failed')
                finish_recovery()
                if goal_limit_reached or (max_explore_goals and len(successful_goals)>=max_explore_goals):
                    goal_limit_reached = True
                    break
                resume_exploration()
                progress_at = now()
                continue
            if (live and max_explore_goals and not goal_limit_reached
                    and state.get('status')==ExploreStatus.EXPLORATION_IN_PROGRESS
                    and len(successful_goals)>=max_explore_goals):
                goal_limit_reached = True
                pause_requested_at = now()
                print('teaching observation goals completed',len(successful_goals),flush=True)
                resume_pub.publish(Bool(data=False))
            if live and explore_radius and not goal_limit_reached:
                if semantic_geometry and not geometry_fresh():
                    goal_limit_reached = True
                    pause_requested_at = now()
                    print('RGB-D geometry stopped; returning with partial map',flush=True)
                    resume_pub.publish(Bool(data=False))
                elif return_requested() or (explore_strip is not None and
                        now()-state.get('strip_progress',progress_at)>120.):
                    goal_limit_reached = True
                    pause_requested_at = now()
                    print('return requested or strip coverage no longer expanding',flush=True)
                    resume_pub.publish(Bool(data=False))
                position = state.get('odom_position')
                if position is not None and (progress_position is None or
                        math.dist(position,progress_position)>=.10):
                    progress_position = position
                    progress_at = now()
                    failed_at_progress = len(failed_goals)
                # Let the explorer blacklist a failed depth frontier and try
                # another. Bound repeated failures without physical progress.
                if rgbd and len(failed_goals)>observed_failed:
                    observed_failed = len(failed_goals)
                    if observed_failed-failed_at_progress<=4:
                        progress_at = now()
                if (state.get('status')==ExploreStatus.EXPLORATION_IN_PROGRESS
                        and now()-progress_at>=(120. if rgbd else 90.)):
                    goal_limit_reached = True
                    pause_requested_at = now()
                    print('exploration stalled; returning with partial map',flush=True)
                    resume_pub.publish(Bool(data=False))
            if live and state.get('status') in ('exploration_complete','exploration_paused'):
                break
            if pause_requested_at is not None:
                require(now()-pause_requested_at<15.,'explorer did not acknowledge pause')
            if not live:
                elapsed = now()-last_save
                if elapsed >= check_seconds and 'moving' in state:
                    # Cancel the simulated goal while the controller still has
                    # fresh sensor input and the driver remains disabled.
                    resume_pub.publish(Bool(data=False))
                    def idle():
                        return (state.get('status') in ('exploration_paused','exploration_complete')
                                and not state.get('navigation_busy',False))
                    spin(15.,idle)
                    require(idle(),'static exploration cancellation timed out')
                    break
                require(elapsed < max(90., check_seconds), 'no velocity from Nav2')
            if live and now()-last_save>30:
                save_grid(state['grid'],folder,'snapshot')
                if 'fused_grid' in state:
                    save_grid(state['fused_grid'],folder,'snapshot_fused')
                last_save = now()
        print('end',state.get('status'),flush=True)
        completed_exploration_goals = len(successful_goals)
        print('exploration goals completed',completed_exploration_goals,flush=True)
        if live and home is not None and return_home_requested(state.get('status'),goal_limit_reached,quick_demo):
            # End the explorer before sending the home action; only one client
            # may submit navigation goals during this transition.
            if 'explore_lite' in children:
                stop('explore_lite')
                children.pop('explore_lite')
            spin(15.,lambda:not state.get('navigation_busy',False))
            require(not state.get('navigation_busy',False),'exploration action still active')
            collecting_exploration_poses = False
            state['phase'] = 'return'
            if quick_demo:
                # Observation goals use a larger tolerance for safe viewing.
                # Tighten the goal checker only after the explorer is stopped.
                client = node.create_client(SetParametersAtomically, '/controller_server/set_parameters_atomically')
                try:
                    spin(5.,client.service_is_ready)
                    require(client.service_is_ready(),'return goal tolerance service unavailable')
                    request = SetParametersAtomically.Request(parameters=[
                        Parameter('goal_checker.xy_goal_tolerance', value=RETURN_XY_TOLERANCE).to_parameter_msg()])
                    future = client.call_async(request)
                    spin(5.,future.done)
                    require(future.done() and future.result().result.successful,'return goal tolerance update failed')
                    print('return xy goal tolerance',RETURN_XY_TOLERANCE,flush=True)
                finally:
                    node.destroy_client(client)
            if voice:
                voice.say('returning',urgent=True)
            goals = []
            origin = (home.pose.position.x,home.pose.position.y)
            for x,y,qx,qy,qz,qw in return_checkpoints(exploration_poses,origin,
                                                       spacing=.35 if depth_only else .5 if rgbd else .8):
                waypoint = PoseStamped()
                waypoint.header.frame_id = 'map'
                waypoint.pose.position.x = x
                waypoint.pose.position.y = y
                waypoint.pose.orientation.x = qx
                waypoint.pose.orientation.y = qy
                waypoint.pose.orientation.z = qz
                waypoint.pose.orientation.w = qw
                goals.append(waypoint)
            print('returning to start',flush=True)

            def cancel_return(accepted, result):
                spin(15.,accepted.done)
                require(accepted.done(),'return goal acceptance unknown')
                handle = accepted.result()
                if not handle.accepted:
                    return
                if result is None:
                    result = handle.get_result_async()
                if not result.done():
                    cancelled = handle.cancel_goal_async()
                    spin(8.,cancelled.done)
                    require(cancelled.done(),'return cancel unavailable')
                    spin(15.,result.done)
                require(result.done(),'return action cancellation failed')

            def navigate_return(goal):
                while True:
                    goal.header.stamp = node.get_clock().now().to_msg()
                    request = NavigateToPose.Goal()
                    request.pose = goal
                    accepted = nav.send_goal_async(request)
                    result = None
                    try:
                        spin(15.,accepted.done)
                        require(accepted.done(),'return goal acceptance unknown')
                        if not accepted.result().accepted:
                            return False
                        result = accepted.result().get_result_async()
                        deadline = now()+300.
                        last_position = state.get('odom_position')
                        last_progress = now()
                        while not result.done() and now()<deadline:
                            spin(.1)
                            position = state.get('odom_position')
                            if position is not None and (last_position is None or
                                    math.dist(position,last_position)>=.10):
                                last_position = position
                                last_progress = now()
                            if now()-last_progress>=(120. if rgbd else 90.):
                                break
                        if not result.done():
                            cancel_return(accepted,result)
                            return False
                        return result.result().status==GoalStatus.STATUS_SUCCEEDED
                    except DriverDisabled as error:
                        begin_recovery(error)
                        cancel_return(accepted,result)
                        spin(8.,lambda:not state.get('navigation_busy',False))
                        require(not state.get('navigation_busy',False),'return action still active')
                        finish_recovery()

            # All sensor modes attempt a current-map global plan first.
            # A blocked route can use this session's measured waypoints.
            if not navigate_return(home):
                print('return via recorded waypoints',flush=True)
                if goals:
                    try:
                        current = tf_buffer.lookup_transform('map','base_footprint',Time()).transform.translation
                        nearest = min(range(len(goals)),key=lambda i: math.hypot(
                            goals[i].pose.position.x-current.x,goals[i].pose.position.y-current.y))
                        goals = goals[nearest:]
                    except Exception as error:
                        print('return pose unavailable; keeping recorded route',repr(error),flush=True)
                for index,goal in enumerate(goals,1):
                    print('return waypoint',index,len(goals),goal.pose.position.x,goal.pose.position.y,flush=True)
                    if not navigate_return(goal):
                        print('return waypoint unavailable; trying next recorded point',index,flush=True)
                require(navigate_return(home),'return navigation failed')
            # The exploration goal checker permits an arbitrary arrival yaw.
            # Restore the measured starting heading using the same Nav2 safety
            # chain and verify both position and orientation after settling.
            def heading(q):
                return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))

            def heading_error():
                current = tf_buffer.lookup_transform('odom_combined','base_footprint',Time())
                require(boundary_pose_age(node.get_clock().now().nanoseconds,
                        (current.header.stamp.sec,current.header.stamp.nanosec),0.) < .5,
                        'return heading odometry stale')
                difference = heading(home_odom_orientation)-heading(current.transform.rotation)
                return math.atan2(math.sin(difference),math.cos(difference))

            spin(2.,lambda:state.get('last')==(0.,0.) and not state.get('navigation_busy',False))
            require(state.get('last')==(0.,0.) and not state.get('navigation_busy',False),
                    'return action did not settle before heading alignment')
            for _ in range(5):
                zero.publish(Twist())
                spin(.05)
            call('/ascend_r550_driver/align_heading',SetBool,SetBool.Request(data=True))
            scanner = ActionClient(node,Spin,'/spin')
            try:
                require(scanner.wait_for_server(timeout_sec=5.),'heading alignment action unavailable')
                for _ in range(10):
                    delta = heading_error()
                    if abs(delta)<=.12:
                        break
                    goal = Spin.Goal()
                    goal.target_yaw = float(max(-math.pi/2,min(math.pi/2,delta)))
                    goal.time_allowance.sec = 35
                    accepted = scanner.send_goal_async(goal)
                    result = None
                    try:
                        spin(10.,accepted.done)
                        require(accepted.done() and accepted.result().accepted,'heading alignment rejected')
                        result = accepted.result().get_result_async()
                        deadline = now()+40.
                        direction = math.copysign(1.,delta)
                        while not result.done() and now()<deadline:
                            spin(.04)
                            remaining = direction*heading_error()
                            rate = direction*state.get('actual_yaw_rate',0.)
                            if now()-state.get('yaw_rate_stamp',0.)<.2 and rate>.08:
                                # The physical chassis continues to rotate while
                                # the action and serial velocity stream decelerate.
                                if remaining <= .10 + .38*rate:
                                    break
                        if not result.done():
                            cancel_return(accepted,result)
                        # Measure only after the actual angular velocity settles.
                        spin(1.5)
                        settled_at = now()
                        settle_deadline = now()+5.
                        while now()<settle_deadline:
                            spin(.05)
                            if (now()-state.get('yaw_rate_stamp',0.)>=.2 or
                                    not abs(state.get('actual_yaw_rate',1.))<=.04):
                                settled_at = now()
                            elif now()-settled_at>=.4:
                                break
                        else:
                            raise RuntimeError('return yaw did not settle with fresh IMU feedback')
                    except DriverDisabled as error:
                        begin_recovery(error)
                        cancel_return(accepted,result)
                        finish_recovery()
                final_heading_error = heading_error()
                print(f'return heading error={math.degrees(final_heading_error):.2f} deg',flush=True)
                require(abs(final_heading_error)<=.15,'return heading alignment failed')
                aligned = tf_buffer.lookup_transform('map','base_footprint',Time()).transform.translation
                require(math.hypot(aligned.x-home.pose.position.x,aligned.y-home.pose.position.y)<=
                        (RETURN_RESIDUAL_LIMIT if quick_demo else .25),
                        'return position outside acceptance after heading alignment')
            finally:
                scanner.destroy()
                call('/ascend_r550_driver/align_heading',SetBool,SetBool.Request(data=False))
            print('returned to start',flush=True)
            if voice:
                voice.say('arrived',urgent=True)
            try:
                stamped = tf_buffer.lookup_transform('map','base_footprint',Time())
                record_pose(stamped)
                final = stamped.transform
                residual = math.hypot(final.translation.x-home.pose.position.x,
                                      final.translation.y-home.pose.position.y)
                print(f'return pose x={final.translation.x:.3f} y={final.translation.y:.3f} '
                      f'residual={residual:.3f}',flush=True)
            except Exception as error:
                print('return pose unavailable',repr(error),flush=True)
        if quick_demo and not return_requested():
            require(reached_viewpoints == 2, f'quick route incomplete: {reached_viewpoints}/2')
        if live and max_explore_goals:
            require(completed_exploration_goals>=max_explore_goals,
                    f'exploration incomplete: {completed_exploration_goals}/{max_explore_goals}')
    finally:
        active = False
        state['phase'] = 'cleanup'
        # Stop the physical output first, even during a lifecycle failure.
        try:
            stop('driver')
        except BaseException as error:
            cleanup_errors['driver'] = repr(error)
            print('cleanup error driver',repr(error),file=sys.stderr,flush=True)
        # Once the motor output is disabled, release perception resources
        # before the Nav2 lifecycle transitions. Keep the map and TF alive
        # until the last measured geometry has been saved.
        for name in ('semantic_bridge','semantic_worker',
                     'octomap_throttle','depth_throttle','depth_camera'):
            try:
                stop(name)
            except BaseException as error:
                cleanup_errors[name] = repr(error)
                print('cleanup error',name,repr(error),file=sys.stderr,flush=True)
        if (rgbd or perception_3d) and state.get('octomap_bytes',0) and children.get('octomap_server') and children['octomap_server'].poll() is None:
            try:
                with (folder/'octomap_save.log').open('w') as log:
                    result = sp.run([str(ROS/'octomap_server/octomap_saver_node'),'--ros-args',
                                     '-p','octomap_path:='+str(folder/'final.bt')],
                                    stdout=log,stderr=sp.STDOUT,timeout=45.)
                saved_map = folder/'final.bt'
                if result.returncode or not saved_map.is_file() or saved_map.stat().st_size==0:
                    cleanup_errors['octomap_save'] = result.returncode or 'empty or missing map'
                    print('octomap save failed',cleanup_errors['octomap_save'],flush=True)
            except (OSError,sp.TimeoutExpired) as error:
                cleanup_errors['octomap_save'] = repr(error)
                print('octomap save failed',repr(error),flush=True)
        shutdown_navigation()
        # Drain scan callbacks before shutting down SLAM's ROS context.
        try:
            stop('laser')
        except BaseException as error:
            cleanup_errors['laser'] = repr(error)
            print('cleanup error laser',repr(error),file=sys.stderr,flush=True)
        # The mapping server has saved its tree and no longer receives clouds.
        # Stop the TF producers before destroying its TF message filter.
        shutdown_order = [name for name in reversed(children) if name != 'octomap_server']
        if 'octomap_server' in children:
            shutdown_order.append('octomap_server')
        for name in shutdown_order:
            try:
                stop(name)
            except BaseException as error:
                cleanup_errors[name] = repr(error)
                print('cleanup error', name, repr(error), file=sys.stderr, flush=True)
        (folder/'RUNNING').unlink(missing_ok=True)
        if 'grid' in state:
            print(save_grid(state['grid'],folder,'final'),flush=True)
        if 'fused_grid' in state:
            print(save_grid(state['fused_grid'],folder,'final_fused'),flush=True)
        if explore_strip is not None and 'bounded_grid' in state:
            print(save_grid(state['bounded_grid'],folder,'final_bounded'),flush=True)
        trace.close()
        if explore_radius:
            pose_trace.close()
            correction_trace.close()
        nav.destroy()
        health_executor.shutdown(timeout_sec=2.)
        health_thread.join(timeout=2.)
        executor.shutdown(timeout_sec=2.)
        resources.close()
        if voice:
            voice.say('failed' if sys.exc_info()[0] is not None else 'stopped',
                      urgent=sys.exc_info()[0] is not None)
            voice.close()
        if rgbd:
            depth_health.close()
            print('depth coverage',state.get('depth_nonempty',0),
                  'nonempty of',state.get('depth_frames',0),'fresh frames',flush=True)
            if desktop_mesh_hz and not depth_memory:
                capture = folder/'mesh_capture.jsonl'
                if not capture.is_file() or not capture.stat().st_size:
                    cleanup_errors['depth_mapping'] = 'no RGB-D mesh capture produced'
            elif not state.get('octomap_bytes',0):
                cleanup_errors['depth_mapping'] = 'no 3D map produced'
        health_node.destroy_node()
        node.destroy_node()
        rclpy.shutdown()
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('child shutdown failed: '+repr(cleanup_errors))


if __name__=='__main__':
    if len(sys.argv)>=3 and sys.argv[1]=='--worker':
        parser = argparse.ArgumentParser()
        parser.add_argument('--rgbd', action='store_true')
        parser.add_argument('--depth-only', action='store_true')
        parser.add_argument('--localization',choices=('wheel-imu','rtabmap'),default='wheel-imu')
        parser.add_argument('--rgb-preview', action='store_true')
        parser.add_argument('--align-depth', action='store_true')
        parser.add_argument('--perception-rgbd', action='store_true')
        parser.add_argument('--perception-3d', action='store_true')
        parser.add_argument('--desktop-mesh-hz', type=float, default=0.)
        parser.add_argument('--semantic-model', choices=MODELS)
        parser.add_argument('--semantic-navigation', action='store_true')
        parser.add_argument('--semantic-hz', type=float)
        parser.add_argument('--voice', dest='voice_enabled', action='store_true')
        parser.add_argument('--voice-device', default='plughw:CARD=Device,DEV=0')
        parser.add_argument('--depth-memory', action='store_true')
        parser.add_argument('--explore-radius', type=float, default=0.)
        parser.add_argument('--explore-strip', type=float, nargs=3)
        parser.add_argument('--quick-demo', action='store_true')
        parser.add_argument('--max-explore-goals', type=int, default=0)
        parser.add_argument('--depth-width', type=int, choices=(320,640), default=640)
        parser.add_argument('--depth-fps', type=int, choices=(15,30), default=30)
        parser.add_argument('--throttle-rgbd', action='store_true')
        parser.add_argument('--octomap-resolution', type=float, default=0.05)
        parser.add_argument('--octomap-hz', type=float)
        parser.add_argument('--check-seconds', type=float, default=0.)
        parser.add_argument('--check-shared-cpu', action='store_true')
        parser.add_argument('--hybrid-3d', action='store_true')
        parser.add_argument('--hd-depth-hz', type=float, default=5.)
        mode = parser.parse_args(sys.argv[3:])
        session(Path(sys.argv[2]), **vars(mode))
    else:
        boot()
