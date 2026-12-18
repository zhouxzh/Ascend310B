"""R550 native Nav2 session. Only the collision monitor publishes to the driver."""
import argparse
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[2]
CFG = HERE/'config'
EXTERNAL = CASE/'ros2/external'
DRIVER = EXTERNAL/'room_driver/install/lib/ascend_r550_driver/r550_driver'
EXPLORER = EXTERNAL/'room_explorer/install/explore_lite/lib/explore_lite/explore'
ATLAS = Path('/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/install/lslidar_driver')
ROS = Path('/opt/ros/humble/lib')
SAFE = '/room/safe_cmd_vel'
PORT = '/dev/wheeltec_controller'
now = time.monotonic


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def boot():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--supervised', action='store_true', help='enable physical motion')
    mode.add_argument('--stop', action='store_true', help='stop the active native session')
    args = parser.parse_args()
    require(os.environ.get('CONDA_DEFAULT_ENV')=='ascend' and
            CASE==Path('/home/HwHiAiUser/Ascend310B/samples/case6'), 'wrong case or environment')
    root = CASE/'reports/8T/driver/nav'
    require(root.resolve()==root,'unexpected report root')
    if args.stop:
        for session_dir in root.glob('*-native'):
            if session_dir.resolve()==session_dir and (session_dir/'RUNNING').is_file():
                (session_dir/'STOP').touch(exist_ok=True)
                print('stop requested',session_dir)
        return
    for device,serial in [(PORT,'0002'),('/dev/wheeltec_lidar','0001')]:
        tty = Path(device).resolve(strict=True).name
        require(Path('/sys/class/tty',tty,'device/../serial').read_text().strip()==serial,'wrong device')
        require(sp.run(['fuser',device]).returncode==1,'serial busy')
    folder = root/(time.strftime('%Y%m%d-%H%M%S')+('-native' if args.supervised else '-native-check'))
    folder.mkdir()
    print(folder,flush=True)
    env = dict(PATH='/usr/bin:/bin',HOME=os.environ['HOME'],ROS_LOCALHOST_ONLY='1',
               ROS_DOMAIN_ID='90',ROS_LOG_DIR=str(folder/'ros'),PYTHONNOUSERSITE='1',
               OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    os.execve('/bin/bash',['bash','-ec',
        'source /opt/ros/humble/setup.bash; source "$1/local_setup.bash"; shift; exec /usr/bin/python3 -Bu "$@"',
        'room',str(EXTERNAL/'explore_326cf8a0/install'),str(HERE/'native_room.py'),
        '--worker',str(folder)],env)


def session(folder):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy
    from rclpy.action import ActionClient
    from nav2_msgs.action import NavigateToPose
    from lifecycle_msgs.srv import ChangeState
    from std_srvs.srv import Trigger, SetBool
    from std_msgs.msg import Bool
    from sensor_msgs.msg import Imu
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import OccupancyGrid
    from explore_lite_msgs.msg import ExploreStatus
    from mapping import save_grid
    require(folder.parent==CASE/'reports/8T/driver/nav' and folder.resolve()==folder
            and os.environ['ROS_LOCALHOST_ONLY']=='1' and os.environ['ROS_DOMAIN_ID']=='90','bad session')
    live = folder.name.endswith('-native')
    rclpy.init(args=[])
    node = rclpy.create_node('room_session')
    children = {}
    state = {}
    gyro = []
    bias = None
    active = False
    durable = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
    imu_pub = node.create_publisher(Imu,'/nav_imu',5)

    def imu(msg):
        if bias is None:
            gyro.append(msg.angular_velocity.z)
        else:
            msg.angular_velocity.z -= bias
            msg.angular_velocity_covariance[8] = .0001
            imu_pub.publish(msg)

    def output(msg):
        state['last'] = (msg.linear.x,msg.angular.z)
        if any(state['last']) and 'moving' not in state:
            state['moving'] = now()
            print('monitor first velocity',state['last'],flush=True)

    node.create_subscription(Imu,'/imu/data_raw',imu,qos_profile_sensor_data)
    node.create_subscription(OccupancyGrid,'/map',lambda m:state.update(grid=m),durable)
    node.create_subscription(Bool,'/ascend_r550_driver/enabled',
                             lambda m:state.update(enabled=m.data,heartbeat=now()),5)
    node.create_subscription(Twist,SAFE,output,1)
    node.create_subscription(ExploreStatus,'/explore/status',
                             lambda m:state.update(status=m.status),durable)
    nav = ActionClient(node,NavigateToPose,'/navigate_to_pose')
    cores = sorted(os.sched_getaffinity(0))
    def start(name,exe,*args):
        core = cores[-1:] if name=='driver' else cores[:-1] or cores
        with (folder/(name+'.log')).open('x') as log:
            prefix = ['bash','-ec','source "$1/setup.bash"; shift; exec "$@"','laser',str(ATLAS.parent)] if name=='laser' else []
            children[name] = sp.Popen(['setpriv','--pdeathsig','SIGINT','taskset','-c',','.join(map(str,core)),*prefix,str(exe),
                                       *([] if name.startswith('fixed_') else ['--ros-args']),*map(str,args)],stdout=log,stderr=sp.STDOUT)
    def server(package,name,*args):
        start(name,ROS/package/name,'--params-file',CFG/'nav.yaml',*args,'--params-file',CFG/'room.yaml')
    def spin(seconds,done=lambda:False):
        until = now()+seconds
        while now()<until and not done():
            require(not (folder/'STOP').exists(),'operator stop')
            for name,proc in children.items():
                require(proc.poll() is None,name+' exited')
            rclpy.spin_once(node,timeout_sec=.02)
            if active:
                require(state.get('enabled') and now()-state['heartbeat']<1.,'driver disarmed')
    def call(path,cls,request):
        client = node.create_client(cls,path)
        try:
            require(client.wait_for_service(timeout_sec=5.),path+' unavailable')
            future = client.call_async(request)
            spin(35.,future.done)
            require(future.done() and future.result().success,path+' failed')
        finally:
            node.destroy_client(client)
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
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=4.)
            except sp.TimeoutExpired:
                child.terminate()
                try:
                    child.wait(timeout=4.)
                except sp.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=4.)
        if child.returncode not in (0, None):
            cleanup_errors[name] = child.returncode
            print('cleanup exit', name, child.returncode, file=sys.stderr, flush=True)
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    signal.signal(signal.SIGINT,interrupt)
    (folder/'RUNNING').write_text(str(os.getpid()))
    try:
        start('laser',ATLAS/'lib/lslidar_driver/lslidar_driver_node',
              '-r','__ns:=/x10','-r','__node:=lslidar_driver_node','--params-file',
              ATLAS/'share/lslidar_driver/config/lslidar_x10.yaml')
        for frame in ('laser','base_link','gyro_link'):
            start('fixed_'+frame,ROS/'tf2_ros/static_transform_publisher',
                  '--frame-id','base_footprint','--child-frame-id',frame,
                  '--x','.121' if frame=='laser' else '0','--z','.15' if frame=='laser' else '0',
                  '--ros-args','-r','__node:=fixed_'+frame)
        start('driver',DRIVER,'-p','port:='+PORT,'-p','calibration_axis:=room','-r','cmd_vel:='+SAFE)
        def stationary_gyro():
            return len(gyro)>=60 and max(map(abs,gyro[-60:]))<.04
        spin(10.,stationary_gyro)
        require(stationary_gyro(),'IMU not stationary')
        bias = statistics.mean(gyro[-60:])
        require(abs(bias)<.01,'IMU bias')
        server('robot_localization','ekf_node','-r','__node:=ekf_filter_node',
               '-r','odometry/filtered:=/odom_combined')
        server('slam_toolbox','async_slam_toolbox_node')
        spin(12.,lambda:'grid' in state)
        require('grid' in state,'map unavailable')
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
        # Humble TimedBehavior creates a publisher for each plugin, including Wait.
        for topic,sources,sink in [('/room/nav_vel',['controller_server','behavior_server','behavior_server'],'velocity_smoother'),
                                   ('/room/smoothed',['velocity_smoother'],'collision_monitor'),
                                   (SAFE,['collision_monitor'],'ascend_r550_driver')]:
            pubs = [e.node_name for e in node.get_publishers_info_by_topic(topic)]
            subs = [e.node_name for e in node.get_subscriptions_info_by_topic(topic)]
            print(topic,pubs,subs,flush=True)
            require(sorted(pubs)==sorted(sources) and sink in subs,'unexpected velocity graph')
        # Send a neutral handshake upstream of the collision monitor before
        # exploration starts. The monitor remains the sole driver publisher.
        zero = node.create_publisher(Twist,'/room/smoothed',1)
        spin(3.,lambda:zero.get_subscription_count()==1)
        require(zero.get_subscription_count()==1,'monitor missing')
        if live:
            call('/ascend_r550_driver/select_navigation',Trigger,Trigger.Request())
            call('/ascend_r550_driver/enable',SetBool,SetBool.Request(data=True))
        for _ in range(5):
            zero.publish(Twist())
            spin(.035)
        node.destroy_publisher(zero)
        spin(.4)
        require(state.get('last')==(0.,0.) and state.get('enabled')==live,'neutral handshake failed')
        active = live
        # The exploration overlay defers progress checks to Nav2 while a goal is active.
        start('explore_lite',EXPLORER,'--params-file',CFG/'explore_lite.yaml')
        last_save = now()
        print('exploration', 'live' if live else 'disabled',flush=True)
        while True:
            spin(.1)
            if state.get('status') in ('exploration_complete','exploration_paused'):
                break
            if not live and ('moving' in state or now()-last_save>90):
                require('moving' in state,'no velocity from Nav2')
                break
            if live and now()-last_save>30:
                save_grid(state['grid'],folder,'snapshot')
                last_save = now()
        print('end',state.get('status'),flush=True)
    finally:
        active = False
        # Stop the physical output first, even during a lifecycle failure.
        for name in ['driver', *reversed(children)]:
            try:
                stop(name)
            except BaseException as error:
                cleanup_errors[name] = repr(error)
                print('cleanup error', name, repr(error), file=sys.stderr, flush=True)
        (folder/'RUNNING').unlink(missing_ok=True)
        if 'grid' in state:
            print(save_grid(state['grid'],folder,'final'),flush=True)
        nav.destroy()
        node.destroy_node()
        rclpy.shutdown()
        if cleanup_errors and sys.exc_info()[0] is None:
            raise RuntimeError('child shutdown failed: '+repr(cleanup_errors))


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--worker':
        session(Path(sys.argv[2]))
    else:
        boot()
