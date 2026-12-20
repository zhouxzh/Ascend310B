"""R550 native Nav2 session. Only the collision monitor publishes to the driver."""
import argparse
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
CFG = HERE/'config'
EXTERNAL = CASE/'ros2/external'
DRIVER = EXTERNAL/'room_driver/install/lib/ascend_r550_driver/r550_driver'
EXPLORER = EXTERNAL/'room_explorer/install/explore_lite/lib/explore_lite/explore'
ATLAS = CASE/'ros2/lidar_ws/install/lslidar_driver'
if not ATLAS.is_dir():
    ATLAS = Path('/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/install/lslidar_driver')
ROS = Path('/opt/ros/humble/lib')
SAFE = '/room/safe_cmd_vel'
PORT = '/dev/wheeltec_controller'
LIDAR_PORT = '/dev/wheeltec_lidar'
now = time.monotonic


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


class DriverDisabled(RuntimeError):
    """The session must terminate when the driver is disabled."""


def return_home_requested(status, goal_limit_reached):
    return status == 'exploration_complete' or (
        status == 'exploration_paused' and goal_limit_reached)


def valid_depth_cloud(msg, ros_now_ns, previous_stamp):
    stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
    age = (ros_now_ns - stamp) / 10**9
    if (stamp <= previous_stamp or not -.05 <= age < 1.
            or msg.header.frame_id != 'camera_depth_optical_frame'
            or not msg.width or not msg.height or msg.point_step < 4
            or msg.row_step < msg.width * msg.point_step
            or len(msg.data) < msg.height * msg.row_step):
        return None
    z = next((f for f in msg.fields if f.name == 'z' and f.datatype == 7
              and f.count == 1 and 0 <= f.offset <= msg.point_step - 4), None)
    if z is None:
        return None
    # Sample across the whole image; reject empty/invalid depth frames.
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
    return (stamp, max(0., age)) if valid >= max(1, math.ceil(samples * .01)) else None


def boot():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--supervised', action='store_true', help='enable physical motion')
    mode.add_argument('--stop', action='store_true', help='stop the active native session')
    parser.add_argument('--rgbd', action='store_true', help='fuse the front Astra S depth cloud')
    parser.add_argument('--rgb-preview', action='store_true', help='publish a 5 Hz JPEG front camera preview')
    parser.add_argument('--depth-memory', action='store_true',
                        help='fuse OctoMap obstacle memory into navigation and exploration maps')
    parser.add_argument('--explore-radius', type=float, default=0.,
                        help='bound exploration around its starting pose (m), then return home')
    parser.add_argument('--max-explore-goals', type=int, default=0,
                        help='return after this many successful exploration goals, or earlier if no frontier remains')
    parser.add_argument('--depth-width', type=int, choices=(320,640), default=640,
                        help='native depth width; height follows the 4:3 sensor mode')
    parser.add_argument('--octomap-resolution', type=float, default=0.05,
                        help='board OctoMap voxel resolution in metres')
    parser.add_argument('--hybrid-3d', action='store_true',
                        help='also publish throttled compressed depth for desktop high-resolution mapping')
    parser.add_argument('--hd-depth-hz', type=float, default=5.,
                        help='compressed depth rate for the desktop mapping branch')
    parser.add_argument('--check-seconds', type=float, default=0.,
                        help='minimum disabled-motion observation time after exploration starts')
    args = parser.parse_args()
    if args.depth_memory and not args.rgbd:
        parser.error('--depth-memory requires --rgbd')
    if args.rgb_preview and not args.rgbd:
        parser.error('--rgb-preview requires --rgbd')
    if not math.isfinite(args.octomap_resolution) or args.octomap_resolution <= 0:
        parser.error('--octomap-resolution must be positive and finite')
    if args.hybrid_3d and not args.rgbd:
        parser.error('--hybrid-3d requires --rgbd')
    if not math.isfinite(args.hd_depth_hz) or not 1. <= args.hd_depth_hz <= 30.:
        parser.error('--hd-depth-hz must be between 1 and 30')
    if not math.isfinite(args.explore_radius) or args.explore_radius < 0:
        parser.error('--explore-radius must be nonnegative and finite')
    if args.max_explore_goals < 0 or (args.max_explore_goals and not args.explore_radius):
        parser.error('--max-explore-goals requires bounded exploration and a nonnegative count')
    if not math.isfinite(args.check_seconds) or args.check_seconds < 0 or (args.supervised and args.check_seconds):
        parser.error('--check-seconds requires disabled-motion mode and a nonnegative value')
    require(os.environ.get('CONDA_DEFAULT_ENV')=='ascend' and
            CASE==Path('/home/HwHiAiUser/Ascend310B/samples/case6'), 'wrong case or environment')
    root = CASE/'docs/evidence/8T/driver/nav'
    require(root.resolve()==root,'unexpected report root')
    if args.stop:
        for session_dir in root.glob('*-native'):
            if session_dir.resolve()==session_dir and (session_dir/'RUNNING').is_file():
                (session_dir/'STOP').touch(exist_ok=True)
                print('stop requested',session_dir)
        return
    for device,serial in [(PORT,'0002'),(LIDAR_PORT,'0001')]:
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
        *(['--rgb-preview'] if args.rgb_preview else []),
        *(['--depth-memory'] if args.depth_memory else []),
        '--explore-radius',str(args.explore_radius),
        '--max-explore-goals',str(args.max_explore_goals),
        '--depth-width',str(args.depth_width),'--check-seconds',str(args.check_seconds),
        *(['--hybrid-3d'] if args.hybrid_3d else []),
        '--hd-depth-hz',str(args.hd_depth_hz),
        '--octomap-resolution',str(args.octomap_resolution)],env)


def session(folder, rgbd=False, depth_width=640, check_seconds=0., depth_memory=False,
            explore_radius=0., max_explore_goals=0, hybrid_3d=False, hd_depth_hz=5.,
            octomap_resolution=0.05, rgb_preview=False):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy, ReliabilityPolicy
    from rclpy.action import ActionClient
    from rclpy.executors import SingleThreadedExecutor
    from nav2_msgs.action import NavigateToPose
    from lifecycle_msgs.srv import ChangeState
    from std_srvs.srv import Trigger, SetBool
    from std_msgs.msg import Bool, String
    from sensor_msgs.msg import Imu, PointCloud2
    from geometry_msgs.msg import PoseStamped, Twist
    from nav_msgs.msg import OccupancyGrid, Odometry
    from action_msgs.msg import GoalStatus, GoalStatusArray
    from rclpy.time import Time
    from tf2_ros import Buffer, TransformListener
    from explore_lite_msgs.msg import ExploreStatus
    from mapping import bounded_grid, merge_occupied_grid, return_checkpoints, save_grid
    require(folder.parent==CASE/'docs/evidence/8T/driver/nav' and folder.resolve()==folder
            and os.environ['ROS_LOCALHOST_ONLY']=='1' and os.environ['ROS_DOMAIN_ID']=='90','bad session')
    live = folder.name.endswith('-native')
    cores = sorted(os.sched_getaffinity(0))
    if len(cores) >= 3:
        os.sched_setaffinity(0, cores[:-1])
    rclpy.init(args=[])
    node = rclpy.create_node('room_session')
    health_node = rclpy.create_node('room_health')
    health_executor = SingleThreadedExecutor()
    health_executor.add_node(health_node)
    children = {}
    state = {}
    gyro = []
    bias = None
    active = False
    durable = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
    latest_sensor = QoSProfile(depth=1,reliability=ReliabilityPolicy.BEST_EFFORT)
    imu_pub = node.create_publisher(Imu,'/nav_imu',5)
    started = now()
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
            imu_pub.publish(msg)

    def output(msg):
        trace_row('cmd',f'{msg.linear.x:.6f}',f'{msg.angular.z:.6f}')
        state['last'] = (msg.linear.x,msg.angular.z)
        if any(state['last']) and 'moving' not in state:
            state['moving'] = now()
            print('monitor first velocity',state['last'],flush=True)

    def odom(msg):
        trace_row('odom',f'{msg.twist.twist.linear.x:.6f}',f'{msg.twist.twist.angular.z:.6f}')
        state['odom_stamp'] = now()
        if state.get('checking') and any(abs(v) > .001 for v in (
                msg.twist.twist.linear.x, msg.twist.twist.linear.y, msg.twist.twist.angular.z)):
            state['check_motion'] = True

    node.create_subscription(Imu,'/imu/data_raw',imu,qos_profile_sensor_data)
    node.create_subscription(Odometry,'/odom',odom,10)
    fused_pub = node.create_publisher(OccupancyGrid,'/room/fused_map',durable) if depth_memory else None
    bounded_pub = node.create_publisher(OccupancyGrid,'/room/exploration_map',durable) if explore_radius else None
    home = None
    exploration_poses = []
    collecting_exploration_poses = True
    if explore_radius:
        tf_buffer = Buffer()
        tf_listener = TransformListener(tf_buffer,node)
        pose_trace = (folder/'pose_trace.csv').open('w',newline='',buffering=1)
        pose_writer = csv.writer(pose_trace)
        pose_writer.writerow(['t_s','tf_sec','tf_nanosec','x_m','y_m','qx','qy','qz','qw','phase'])

        def record_pose(stamped=None):
            if home is None:
                return
            if stamped is None:
                if not tf_buffer.can_transform('map','base_footprint',Time()):
                    return
                stamped = tf_buffer.lookup_transform('map','base_footprint',Time())
            p, q = stamped.transform.translation, stamped.transform.rotation
            pose_writer.writerow([f'{now()-started:.6f}',stamped.header.stamp.sec,
                                  stamped.header.stamp.nanosec,p.x,p.y,q.x,q.y,q.z,q.w,
                                  'exploration' if collecting_exploration_poses else 'return'])
            if collecting_exploration_poses:
                exploration_poses.append((p.x,p.y,q.x,q.y,q.z,q.w))

        node.create_timer(.5,lambda:record_pose())

    def publish_boundary(merged):
        if bounded_pub is None or home is None:
            return
        bounded = OccupancyGrid()
        bounded.header = merged.header
        bounded.info = merged.info
        bounded.data = bounded_grid(merged,home.pose.position.x,home.pose.position.y,explore_radius)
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
        if key=='grid' and not depth_memory:
            publish_boundary(msg)
        if fused_pub is None or 'grid' not in state or 'projection' not in state:
            return
        base = state['grid']
        merged = OccupancyGrid()
        merged.header = base.header
        merged.info = base.info
        merged.data = merge_occupied_grid(base,state['projection'])
        previous = state.get('fused_grid')
        if previous is not None and previous.info == merged.info and previous.data == merged.data:
            return
        state['fused_grid'] = merged
        fused_pub.publish(merged)
        publish_boundary(merged)

    node.create_subscription(OccupancyGrid,'/map',lambda m:update_map('grid',m),durable)
    if depth_memory:
        node.create_subscription(OccupancyGrid,'/projected_map',lambda m:update_map('projection',m),durable)
    def driver_enabled(msg):
        state.update(enabled=msg.data,heartbeat=now())
        if msg.data and state.get('checking'):
            state['check_enabled'] = True
    health_node.create_subscription(Bool,'/ascend_r550_driver/enabled',driver_enabled,1)
    health_node.create_subscription(String,'/ascend_r550_driver/stop_reason',
                             lambda m:state.update(stop_reason=m.data),1)
    node.create_subscription(Twist,SAFE,output,1)
    def explore_status(message):
        state['status'] = message.status
        state['status_revision'] = state.get('status_revision',0)+1

    node.create_subscription(ExploreStatus,'/explore/status',explore_status,durable)
    if rgbd:
        from octomap_msgs.msg import Octomap
        def depth(msg):
            checked = valid_depth_cloud(msg, health_node.get_clock().now().nanoseconds,
                                        state.get('depth_source_stamp', 0))
            if checked is not None:
                stamp, age = checked
                state.update(depth_source_stamp=stamp, depth_stamp=now()-age)
        health_node.create_subscription(PointCloud2,'/room/depth_navigation',
                                 depth,latest_sensor)
        node.create_subscription(Octomap,'/octomap_binary',
                                 lambda msg:state.update(octomap_bytes=len(msg.data)),durable)
    nav = ActionClient(node,NavigateToPose,'/navigate_to_pose')
    successful_goals = set()
    if explore_radius:
        def navigation_status(message):
            state['navigation_busy'] = any(s.status in (GoalStatus.STATUS_ACCEPTED,
                GoalStatus.STATUS_EXECUTING,GoalStatus.STATUS_CANCELING) for s in message.status_list)
            successful_goals.update(bytes(s.goal_info.goal_id.uuid) for s in message.status_list
                                    if s.status==GoalStatus.STATUS_SUCCEEDED)
        node.create_subscription(GoalStatusArray,'/navigate_to_pose/_action/status',navigation_status,durable)
    health_thread = threading.Thread(target=health_executor.spin,daemon=True)
    health_thread.start()
    def start(name,exe,*args):
        # Reserve one CPU for serial I/O and the driver's DDS threads. All
        # other work shares the remaining CPUs; moving feedback never waits
        # behind a scan match or point cloud callback on the reserved core.
        if len(cores) >= 3:
            core = cores[-1:] if name=='driver' else cores[:-1]
        else:
            core = cores
        with (folder/(name+'.log')).open('x') as log:
            overlay = {'laser': ATLAS.parent, 'depth_camera': CASE/'ros2/astra_ws/install'}.get(name)
            prefix = ['bash','-ec','source "$1/setup.bash"; shift; exec "$@"',name,str(overlay)] if overlay else []
            priority = ['nice','-n','10'] if name.startswith('octomap') else []
            if name in ('depth_camera','planner_server','explore_lite'):
                priority = ['nice','-n','3']
            cli_tool = name.startswith('fixed_') or name in ('depth_camera','depth_throttle','octomap_throttle','slam_scan_throttle')
            children[name] = sp.Popen(['setpriv','--pdeathsig','SIGINT','taskset','-c',','.join(map(str,core)),*priority,*prefix,str(exe),
                                       *([] if cli_tool else ['--ros-args']),*map(str,args)],stdout=log,stderr=sp.STDOUT,
                                      start_new_session=(name=='depth_camera'))
    def server(package,name,*args):
        fusion = ['--params-file',CFG/'rgbd.yaml'] if rgbd and name in ('planner_server','controller_server','collision_monitor') else []
        if depth_memory and name in ('planner_server','controller_server'):
            fusion.extend(['--params-file',CFG/'depth_memory.yaml'])
        if explore_radius and name=='planner_server':
            fusion.extend(['--params-file',CFG/'bounded_exploration.yaml'])
        start(name,ROS/package/name,'--params-file',CFG/'nav.yaml',*args,'--params-file',CFG/'room.yaml',*fusion)
    def spin(seconds,done=lambda:False):
        until = now()+seconds
        while now()<until and not done():
            require(not (folder/'STOP').exists(),'operator stop')
            for name,proc in children.items():
                require(proc.poll() is None,name+' exited')
            rclpy.spin_once(node,timeout_sec=.02)
            if active:
                if not state.get('enabled'):
                    raise DriverDisabled('driver reported disabled: '+state.get('stop_reason','unknown'))
                require(now()-state['heartbeat']<1.,'driver status heartbeat overdue')
                if rgbd:
                    require(now()-state.get('depth_stamp',0)<1.,'depth cloud timeout')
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
                    and state['status']==ExploreStatus.EXPLORATION_IN_PROGRESS)
        spin(8.,acknowledged)
        require(acknowledged(),'exploration resume not acknowledged')
    def activate(name):
        for step in (1,3):
            request = ChangeState.Request()
            request.transition.id = step
            call('/'+name+'/change_state',ChangeState,request)
        print('active',name,flush=True)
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
    (folder/'RUNNING').write_text(str(os.getpid()))
    try:
        start('laser',ATLAS/'lib/lslidar_driver/lslidar_driver_node',
              '-r','__ns:=/x10','-r','__node:=lslidar_driver_node','--params-file',
              CFG/'lidar_m10p_top.yaml')
        for frame in ('laser','base_link','gyro_link'):
            start('fixed_'+frame,ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','base_footprint','--child-frame-id',frame,
                  '--x','.121' if frame=='laser' else '0','--z','.22' if frame=='laser' else '0',
                  '--ros-args','-r','__node:=fixed_'+frame)
        if rgbd:
            start('fixed_camera_link',ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','base_footprint','--child-frame-id','camera_link',
                  '--x','.205','--z','.15','--ros-args','-r','__node:=fixed_camera_link')
            start('depth_camera',Path('/opt/ros/humble/bin/ros2'),
                  'launch',CASE/'ros2/astra_preview/preview.launch.py',
                  f'enable_color:={str(rgb_preview).lower()}','publish_previews:=false',
                  *(['publish_rgb_preview:=true'] if rgb_preview else []),
                  f'depth_width:={depth_width}',f'depth_height:={depth_width * 3 // 4}',
                  f'pointcloud_decimation:={depth_width // 80}',
                  *(['publish_depth_preview:=true',f'depth_preview_hz:={hd_depth_hz}']
                    if hybrid_3d else []))
            start('depth_throttle',ROS/'topic_tools/throttle',
                  'messages','/camera/preview/depth/points','8.0','/room/depth_navigation')
            spin(25.,lambda:'depth_stamp' in state)
            require(now()-state.get('depth_stamp',0)<1.,'depth cloud unavailable')
        start('driver',DRIVER,'-p','port:='+PORT,'-p','calibration_axis:=room','-r','cmd_vel:='+SAFE)
        def stationary_gyro():
            return len(gyro)>=60 and max(map(abs,gyro[-60:]))<.04
        spin(10.,stationary_gyro)
        require(stationary_gyro(),'IMU not stationary')
        bias = statistics.mean(gyro[-60:])
        require(abs(bias)<.01,'IMU bias')
        server('robot_localization','ekf_node','-r','__node:=ekf_filter_node',
               '-r','odometry/filtered:=/odom_combined')
        if rgbd or explore_radius:
            # SLAM only needs keyframe-rate scans at walking speed. Collision
            # monitoring and the obstacle layers continue to use raw /scan.
            start('slam_scan_throttle',ROS/'topic_tools/throttle',
                  'messages','/scan','5.0','/room/slam_scan')
            server('slam_toolbox','async_slam_toolbox_node','-r','/scan:=/room/slam_scan')
        else:
            server('slam_toolbox','async_slam_toolbox_node')
        spin(12.,lambda:'grid' in state)
        require('grid' in state,'map unavailable')
        if rgbd:
            start('octomap_throttle',ROS/'topic_tools/throttle',
                  'messages','/room/depth_navigation','0.5' if depth_memory else '4.0','/room/octomap_points')
            projection = ['-p','occupancy_min_z:=0.05','-p','occupancy_max_z:=1.0'] if depth_memory else []
            start('octomap_server',ROS/'octomap_server/octomap_server_node',
                  '-p','frame_id:=map','-p',f'resolution:={octomap_resolution}',
                  '-p','sensor_model.max_range:=2.0',*projection,
                  '-r','cloud_in:=/room/octomap_points')
            spin(15.,lambda:state.get('octomap_bytes',0)>0)
            require(state.get('octomap_bytes',0)>0,'octomap unavailable')
            if depth_memory:
                spin(15.,lambda:'fused_grid' in state)
                require('fused_grid' in state,'fused occupancy map unavailable')
            print('octomap active',f'resolution={octomap_resolution}',flush=True)
            if hybrid_3d:
                print('hybrid3d active',f'depth={depth_width}x{depth_width * 3 // 4}',
                      f'compressed_hz={hd_depth_hz}',flush=True)
        if explore_radius:
            spin(10.,lambda:tf_buffer.can_transform('map','base_footprint',Time()))
            transform = tf_buffer.lookup_transform('map','base_footprint',Time()).transform
            home = PoseStamped()
            home.header.frame_id = 'map'
            home.pose.position.x = transform.translation.x
            home.pose.position.y = transform.translation.y
            home.pose.orientation = transform.rotation
            publish_boundary(state['fused_grid'] if depth_memory else state['grid'])
            print('exploration center',home.pose.position.x,home.pose.position.y,'radius',explore_radius,flush=True)
        params = ['-r','/nav_scan:=/scan','--params-file',CFG/'diff_straight.yaml',
                  '--params-file',CFG/'lite_planner.yaml','--params-file',CFG/'track.yaml']
        server('nav2_planner','planner_server',*params)
        server('nav2_controller','controller_server',*params,'-r','cmd_vel:=/room/nav_vel')
        server('nav2_behaviors','behavior_server','-r','cmd_vel:=/room/nav_vel')
        server('nav2_velocity_smoother','velocity_smoother','-r','cmd_vel:=/room/nav_vel',
               '-r','cmd_vel_smoothed:=/room/smoothed')
        server('nav2_collision_monitor','collision_monitor')
        server('nav2_bt_navigator','bt_navigator','-p','default_nav_to_pose_bt_xml:='+str(CFG/'room.xml'),
               '-p','default_nav_through_poses_bt_xml:='+str(CFG/'room.xml'))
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
        for topic,sources,sink in [('/room/nav_vel',['controller_server','behavior_server','behavior_server','behavior_server'],'velocity_smoother'),
                                   ('/room/smoothed',['velocity_smoother'],'collision_monitor'),
                                   (SAFE,['collision_monitor'],'ascend_r550_driver')]:
            pubs = [e.node_name for e in node.get_publishers_info_by_topic(topic)]
            subs = [e.node_name for e in node.get_subscriptions_info_by_topic(topic)]
            print(topic,pubs,subs,flush=True)
            require(sorted(pubs)==sorted(sources) and sink in subs,'unexpected velocity graph')
        explore_topic = '/room/exploration_map' if explore_radius else '/room/fused_map'
        explore_params = ['-p','costmap_topic:='+explore_topic,
                          '-p','costmap_updates_topic:='+explore_topic+'_updates'] if depth_memory or explore_radius else []
        if live and explore_radius:
            # Discover the explorer and its action connections with the motor
            # disabled. Use explore_lite's own pause/resume interface to avoid
            # startup DDS contention after the driver has been armed.
            resume_pub = node.create_publisher(Bool,'/explore/resume',1)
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
        if live:
            call('/ascend_r550_driver/select_navigation',Trigger,Trigger.Request())
            call('/ascend_r550_driver/enable',SetBool,SetBool.Request(data=True))
        for _ in range(5):
            zero.publish(Twist())
            spin(.035)
        spin(.4)
        require(state.get('last')==(0.,0.) and state.get('enabled')==live,'neutral handshake failed')
        active = live
        if not live:
            state.pop('moving', None)
            state['checking'] = True
        if live and explore_radius:
            resume_exploration()
        else:
            start('explore_lite',EXPLORER,'--params-file',CFG/'explore_lite.yaml',*explore_params)
        last_save = now()
        print('exploration', 'live' if live else 'disabled',flush=True)
        goal_limit_reached = False
        while True:
            spin(.1)
            if (live and max_explore_goals and not goal_limit_reached
                    and state.get('status')==ExploreStatus.EXPLORATION_IN_PROGRESS
                    and len(successful_goals)>=max_explore_goals):
                goal_limit_reached = True
                print('teaching observation goals completed',len(successful_goals),flush=True)
                resume_pub.publish(Bool(data=False))
            if live and state.get('status') in ('exploration_complete','exploration_paused'):
                break
            if not live:
                elapsed = now()-last_save
                if elapsed >= check_seconds and 'moving' in state:
                    break
                require(elapsed < max(90., check_seconds), 'no velocity from Nav2')
            if live and now()-last_save>30:
                save_grid(state['grid'],folder,'snapshot')
                if 'fused_grid' in state:
                    save_grid(state['fused_grid'],folder,'snapshot_fused')
                last_save = now()
        print('end',state.get('status'),flush=True)
        if live and home is not None and return_home_requested(state.get('status'),goal_limit_reached):
            # End the explorer before sending the home action; only one client
            # may submit navigation goals during this transition.
            stop('explore_lite')
            children.pop('explore_lite')
            spin(15.,lambda:not state.get('navigation_busy',False))
            require(not state.get('navigation_busy',False),'exploration action still active')
            collecting_exploration_poses = False
            goals = []
            origin = (home.pose.position.x,home.pose.position.y)
            for x,y,qx,qy,qz,qw in return_checkpoints(exploration_poses,origin):
                waypoint = PoseStamped()
                waypoint.header.frame_id = 'map'
                waypoint.pose.position.x = x
                waypoint.pose.position.y = y
                waypoint.pose.orientation.x = qx
                waypoint.pose.orientation.y = qy
                waypoint.pose.orientation.z = qz
                waypoint.pose.orientation.w = qw
                goals.append(waypoint)
            goals.append(home)
            print('returning to start',flush=True)
            for index,goal in enumerate(goals,1):
                goal.header.stamp = node.get_clock().now().to_msg()
                request = NavigateToPose.Goal()
                request.pose = goal
                print('return waypoint',index,len(goals),goal.pose.position.x,goal.pose.position.y,flush=True)
                accepted = nav.send_goal_async(request)
                spin(15.,accepted.done)
                require(accepted.done() and accepted.result().accepted,'return goal rejected')
                result = accepted.result().get_result_async()
                while not result.done():
                    spin(.1)
                if result.result().status!=GoalStatus.STATUS_SUCCEEDED:
                    if goal is home:
                        raise RuntimeError('return navigation failed')
                    print('return waypoint unavailable; Nav2 will plan to next recorded point',index,flush=True)
            print('returned to start',flush=True)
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
    finally:
        active = False
        # Stop the physical output first, even during a lifecycle failure.
        try:
            stop('driver')
        except BaseException as error:
            cleanup_errors['driver'] = repr(error)
            print('cleanup error driver',repr(error),file=sys.stderr,flush=True)
        # Freeze the OctoMap input before saving or tearing down its server.
        try:
            stop('octomap_throttle')
        except BaseException as error:
            cleanup_errors['octomap_throttle'] = repr(error)
            print('cleanup error octomap_throttle',repr(error),file=sys.stderr,flush=True)
        if rgbd and state.get('octomap_bytes',0) and children.get('octomap_server') and children['octomap_server'].poll() is None:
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
        # Drain scan callbacks before shutting down SLAM's ROS context.
        try:
            stop('laser')
        except BaseException as error:
            cleanup_errors['laser'] = repr(error)
            print('cleanup error laser',repr(error),file=sys.stderr,flush=True)
        for name in reversed(children):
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
        trace.close()
        if explore_radius:
            pose_trace.close()
        nav.destroy()
        health_executor.shutdown(timeout_sec=2.)
        health_thread.join(timeout=2.)
        health_node.destroy_node()
        node.destroy_node()
        rclpy.shutdown()
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('child shutdown failed: '+repr(cleanup_errors))


if __name__=='__main__':
    if len(sys.argv)>=3 and sys.argv[1]=='--worker':
        parser = argparse.ArgumentParser()
        parser.add_argument('--rgbd', action='store_true')
        parser.add_argument('--rgb-preview', action='store_true')
        parser.add_argument('--depth-memory', action='store_true')
        parser.add_argument('--explore-radius', type=float, default=0.)
        parser.add_argument('--max-explore-goals', type=int, default=0)
        parser.add_argument('--depth-width', type=int, choices=(320,640), default=640)
        parser.add_argument('--octomap-resolution', type=float, default=0.05)
        parser.add_argument('--check-seconds', type=float, default=0.)
        parser.add_argument('--hybrid-3d', action='store_true')
        parser.add_argument('--hd-depth-hz', type=float, default=5.)
        mode = parser.parse_args(sys.argv[3:])
        session(Path(sys.argv[2]),mode.rgbd,mode.depth_width,mode.check_seconds,mode.depth_memory,
                mode.explore_radius,mode.max_explore_goals,mode.hybrid_3d,mode.hd_depth_hz,
                mode.octomap_resolution,mode.rgb_preview)
    else:
        boot()
