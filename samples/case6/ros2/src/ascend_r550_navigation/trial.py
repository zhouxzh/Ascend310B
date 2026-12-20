"""One board-local Humble trial. No persistent services or environment changes."""
import argparse
import os
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path
from contextlib import ExitStack

HERE = Path(__file__).resolve().parent
LITE = HERE.parents[1]/'external'/'explore_326cf8a0'/'install'
ROOM_EXE = HERE.parents[1]/'external/room_driver/install/lib/ascend_r550_driver/r550_driver'
ROOM_EXPLORER = HERE.parents[1]/'external/room_explorer/install/explore_lite/lib/explore_lite/explore'
CASE = HERE.parents[2]
sys.path.insert(0, str(CASE))
from chassis.r550_ground import ATLAS, EXE, LASER, PORT, check


def supervise(driver, shell, env, topic, folder, stop, limit, radius):
    """Monitor the driver. In room mode only one process may own the port."""
    continuous = env.get('R550_PERSISTENT')=='1'
    parent, child = socket.socketpair()
    with parent, child:
        parent.settimeout(.25)
        args = [str(HERE/'probe.py'),'explore',str(folder),topic,
                str(child.fileno()),str(limit),str(radius)]
        worker = sp.Popen(shell+['/usr/bin/python3','-Bu',*args],
                          env=env, pass_fds=(child.fileno(),))
        child.close()
        current = None
        deadline = time.monotonic()+90+limit*55
        switches = 0
        try:
            while worker.poll() is None:
                check(time.monotonic()<deadline, 'mission timeout')
                check(current is None or current.poll() is None, 'driver lost')
                try:
                    key = parent.recv(1)
                except socket.timeout:
                    continue
                if not key:
                    break
                check(key in (b'0',b'F',b'L',b'R') and switches<=limit, 'axis request')
                check((key==b'0') == (switches==0), 'initial read-only required')
                check(not continuous or switches==0,'unexpected driver restart')
                if current is not None:
                    stop(current)
                    check(current.returncode==0, 'driver shutdown')
                check(sp.run(['fuser',PORT]).returncode==1, 'controller busy')
                axis = {b'0':'readonly',b'F':'forward',b'L':'left',b'R':'right'}[key]
                args = driver.copy()
                if continuous:
                    axis = 'room'
                    args += ['-p','calibration_axis:=room']
                elif key!=b'0':
                    args += ['-p','calibration_axis:='+axis]
                with (folder/f'{switches:03d}-{axis}.log').open('x') as log:
                    current = sp.Popen(shell+args,env=env,stdout=log,stderr=sp.STDOUT)
                switches += 1
                parent.sendall(key)
            check(worker.wait(timeout=5)==0, 'exploration stopped, review report')
        finally:
            try:
                if current is not None:
                    stop(current)
                    check(current.returncode==0, 'final driver shutdown')
            finally:
                stop(worker)


def run(mode, limit=1, radius=1., inspected=False, first_left=False,
        measured_width=False,forward_only=False,check_controller=False,top=False):
    viewing = mode=='lite-view'
    if viewing:
        check(top,'view requires top scan')
        mode = 'lite-check'
    shadow = mode=='lite-track-check'
    if shadow:
        check(top,'tracking requires top scan')
        mode = 'lite-check'
    if top:
        check(not inspected and mode in ('explore-preview','lite-preview','lite-room','lite-check'),
              'top X10 requires full scan without old masks')
    verify = mode == 'lite-check'
    room = mode in ('lite-room','lite-check')
    if room:
        check((inspected or top) and measured_width and not (first_left or forward_only or check_controller),
              'room requires verified geometry and automatic direction')
        mode = 'explore'
    check(CASE == Path('/home/HwHiAiUser/Ascend310B/samples/case6') and
          os.getenv('CONDA_DEFAULT_ENV') == 'ascend', 'dedicated board only')
    for port, serial in [(PORT, '0002'), (LASER, '0001')]:
        tty = Path(port).resolve(strict=True).name
        check(Path('/sys/class/tty', tty, 'device/../serial').read_text().strip() == serial,
              'wrong device')
        check(sp.run(['fuser', port]).returncode == 1, 'port busy')
    root = CASE/'docs/evidence/8T/driver/nav'
    check(root.resolve() == root, 'report path')
    folder = root/(time.strftime('%Y%m%d-%H%M%S-') + ('lite-view' if viewing else 'lite-track-check' if shadow else 'lite-check' if verify else 'lite-room' if room else mode))
    folder.mkdir(parents=True)
    print(folder, flush=True)
    env = dict(HOME=os.environ['HOME'], PATH='/usr/bin:/bin', ROS_DOMAIN_ID='88',
               ROS_LOCALHOST_ONLY='1', ROS_LOG_DIR=str(folder/'ros'), PYTHONNOUSERSITE='1',
               PYTHONDONTWRITEBYTECODE='1', OPENBLAS_NUM_THREADS='1')
    if mode in ('explore','explore-preview'):
        env.update(R550_INSPECTED_POSTS=str(int(inspected)), R550_FIRST_LEFT=str(int(first_left)))
        env.update(R550_WIDTH_24=str(int(measured_width)), R550_FORWARD_ONLY=str(int(forward_only)))
    shell = ['bash','-ec','source /opt/ros/humble/setup.bash; exec "$@"','ros']
    if mode=='lite-preview' or room:
        check((LITE/'local_setup.bash').is_file(),'build explore_lite first')
        env.update(R550_INSPECTED_POSTS=str(int(inspected)), ROS_DOMAIN_ID='90' if room else '89',
                   R550_WIDTH_24=str(int(measured_width)))
        if room:
            env['R550_LITE_ROOM']='1'
            check(ROOM_EXE.is_file(),'build persistent room driver first')
            check(ROOM_EXPLORER.is_file(),'build room explorer first')
            env['R550_PERSISTENT']='1'
            if viewing:
                env['R550_VIEW_ONLY']='1'
            elif top and (shadow or not verify):
                env['R550_TRACK'] = 'shadow' if shadow else 'live'
            elif verify:
                env['R550_LINK_CHECK']='1'
    control_cpu,compute_cpu = [],[]
    if room:
        cores = sorted(os.sched_getaffinity(0))
        if len(cores)>=3:
            control_cpu = ['/usr/bin/taskset','-c',str(cores[-1])]
            compute_cpu = ['/usr/bin/taskset','-c',','.join(map(str,cores[:-1]))]
            env.update(OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            print('driver/probe CPU',cores[-1],'SLAM/Nav2 CPUs',cores[:-1],flush=True)
    cfg = ['--params-file', str(HERE/'config/nav.yaml')]
    if top:
        env['R550_TOP_SCAN']='1'
    topic = '/case6_guard/forward_' + str(os.getpid())
    processes = []

    def stop(p):
        if p.poll() is None:
            p.send_signal(signal.SIGINT)
            try:
                p.wait(timeout=5)
            except sp.TimeoutExpired:
                p.terminate()
                p.wait(timeout=3)

    with ExitStack() as stack:
        def start(name, args, prefix=shell):
            file = stack.enter_context((folder/(name+'.log')).open('x'))
            affinity = compute_cpu if name in ('async_slam_toolbox_node','planner_server',
                                               'controller_server','explore_lite') else []
            p = sp.Popen(affinity+prefix+list(map(str, args)), stdout=file, stderr=sp.STDOUT, env=env)
            processes.append(p)
            stack.callback(stop, p)

        def node(pkg, exe, *args):
            start(exe, ['/opt/ros/humble/lib/'+pkg+'/'+exe, '--ros-args', *cfg, *args])

        lidar = ATLAS/'lslidar_driver'
        start('laser', [lidar/'lib/lslidar_driver/lslidar_driver_node','--ros-args',
              '-r','__ns:=/x10','-r','__node:=lslidar_driver_node','--params-file',
              HERE/'config/lidar_m10p_top.yaml' if top else lidar/'share/lslidar_driver/config/lslidar_x10.yaml'],
              ['bash','-ec','source "$1/setup.bash"; shift; exec "$@"','laser',str(ATLAS)])
        for frame, x in [('laser', '.121'), ('gyro_link', '0'), ('base_link','0')]:
            start('tf_'+frame, ['/opt/ros/humble/lib/tf2_ros/static_transform_publisher',
                  '--x', x, '--z','.22' if top and frame=='laser' else '0',
                  '--frame-id','base_footprint','--child-frame-id',frame,
                  '--ros-args','-r','__node:=fixed_'+frame])
        node('robot_localization','ekf_node','-r','__node:=ekf_filter_node',
             '-r','odometry/filtered:=/odom_combined')
        slam_args = []
        if mode in ('explore','explore-preview','lite-preview'):
            slam_args = ['-p','minimum_travel_distance:=0.0','-p','scan_topic:=/explore_scan']
            if room and top:
                # Keep integrating stationary scans to fill angular gaps
                # before the first path. Bound graph insertions, not raw TF.
                slam_args += ['-p','scan_queue_size:=3','-p','minimum_time_interval:=1.0']
        node('slam_toolbox','async_slam_toolbox_node',*slam_args)
        scan_args = ['-r','/nav_scan:=/scan_filtered'] if env.get('R550_INSPECTED_POSTS')=='1' else []
        if top:
            scan_args = ['-r','/nav_scan:=/scan']
        if env.get('R550_WIDTH_24')=='1':
            # NavFn uses inscribed radius for inflation. Use the axle-relative
            # rectangle for straight plans, backed by the full forward sweep.
            scan_args += ['--params-file',str(HERE/'config/diff_straight.yaml')]
        planner_args = ['--params-file',HERE/'config/lite_planner.yaml'] if mode=='lite-preview' or room else []
        if env.get('R550_TRACK'):
            profile = ['--params-file',str(HERE/'config/track.yaml')]
            planner_args += profile
        node('nav2_planner','planner_server',*scan_args,*planner_args)
        if env.get('R550_TRACK'):
            scan_args += profile
        if check_controller:
            check(mode=='lite-preview','controller preview only')
            env['R550_CHECK_CONTROLLER']='1'
            scan_args += ['-p','FollowPath.use_rotate_to_heading:=true',
                          '-p','FollowPath.rotate_to_heading_min_angle:=0.1',
                          '-p','FollowPath.rotate_to_heading_angular_vel:=0.4']
        node('nav2_controller','controller_server','-r','cmd_vel:=/nav_candidate',*scan_args)
        driver = [ROOM_EXE if room else EXE,'--ros-args','-p','port:='+PORT,'-r','/cmd_vel:='+topic]
        if mode in ('forward','mapping'):
            driver += ['-p','calibration_axis:=forward']
        if room and not viewing:
            start('explore_lite',[ROOM_EXPLORER,'--ros-args',
                  '--params-file',HERE/'config/explore_lite.yaml','-r','__ns:=/case6_room'],
                  ['bash','-ec','source /opt/ros/humble/setup.bash; source "$1/local_setup.bash"; shift; exec "$@"',
                   'lite',str(LITE)])
        if mode=='explore':
            worker_shell = (['bash','-ec','source /opt/ros/humble/setup.bash; source "$1/local_setup.bash"; shift; exec "$@"',
                             'room',str(LITE)] if room else shell)
            supervise(driver,control_cpu+worker_shell,env,topic,folder,stop,limit,radius)
        else:
            start('driver', driver)
            if mode=='lite-preview':
                start('explore_lite',[LITE/'explore_lite/lib/explore_lite/explore','--ros-args',
                      '--params-file',HERE/'config/explore_lite.yaml',
                      '-r','__ns:=/case6_preview'],
                      ['bash','-ec','source /opt/ros/humble/setup.bash; source "$1/local_setup.bash"; shift; exec "$@"',
                       'lite',str(LITE)])
            sp.run(shell+['/usr/bin/python3','-Bu',str(HERE/'probe.py'),mode,str(folder),topic,
                          str(radius)],
                   env=env, timeout=130, check=True)
        check(all(p.poll() is None for p in processes), 'node exited')
    check(sp.run(['fuser', PORT, LASER]).returncode == 1, 'serial busy')
    print('released', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['plan','static','forward','preview','mapping',
                                         'explore-preview','explore','lite-preview','lite-room','lite-check','lite-track-check','lite-view'])
    parser.add_argument('--max-actions',type=int)
    parser.add_argument('--radius',type=float)
    parser.add_argument('--supervised',action='store_true')
    parser.add_argument('--inspected-posts',action='store_true')
    parser.add_argument('--top-scan',action='store_true')
    parser.add_argument('--first-left',action='store_true')
    parser.add_argument('--width-24-confirmed',action='store_true',
                        help='verified no more than 12 cm each side including attachments')
    parser.add_argument('--forward-only',action='store_true')
    parser.add_argument('--check-controller',action='store_true')
    opts = parser.parse_args()
    if opts.max_actions is None:
        opts.max_actions = 80 if opts.mode in ('lite-room','lite-view') else 1
    if opts.radius is None:
        opts.radius = 8. if opts.mode in ('lite-room','lite-track-check') else 1.
    if opts.check_controller and opts.mode!='lite-preview':
        parser.error('--check-controller requires lite-preview')
    if opts.forward_only and opts.first_left:
        parser.error('conflicting directions')
    if opts.mode in ('explore','lite-room') and not opts.supervised:
        parser.error('live exploration needs an on-site observer and a cleared, closed room')
    if not (1<=opts.max_actions<=80 and .6<=opts.radius<=8):
        parser.error('invalid action or radius limit')
    run(opts.mode,opts.max_actions,opts.radius,opts.inspected_posts,opts.first_left,
        opts.width_24_confirmed,opts.forward_only,opts.check_controller,opts.top_scan)
