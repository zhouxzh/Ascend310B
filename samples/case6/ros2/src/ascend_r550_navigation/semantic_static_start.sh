#!/usr/bin/env bash
# Sensor-only session for the parked R550. Never launches the motor driver.
set -e
cd "$(dirname -- "$0")/../../.."
if test "$#" -ne 1; then echo "Pass a new relative evidence session directory"; exit 1; fi
d="$1"
case "$d" in docs/evidence/8T/driver/nav/*) ;; *) echo "Invalid evidence path"; exit 1;; esac
if test -e "$d"; then echo "Choose a fresh session directory"; exit 1; fi
if pgrep -f '[/]ascend_r550_driver/r550_driver|[p]ython.*native_room.py|[s]emantic_static_worker.py' >/dev/null; then
    echo "An existing motion or perception session is active; stop it first"; exit 1
fi
mkdir -p "$d"; chmod 700 "$d"
printf '%s  %s\n' ca9e61a16fbd9fd764108fcbdb6d5772eddeb8925a58339f3a7bea10e7418bf6 models/om/8T/emsanet_sunrgbd_480x640.om 15f7fe517aec8b2640bb7d7260b0ad43a3cc3efb4b697d9706ae2712d9db13f9 models/om/8T/dr_spaam.om | sha256sum -c
start() {
    local name=$1; shift
    nohup "$@" > "$d/$name.log" 2>&1 < /dev/null &
    echo "$!" > "$d/$name.pid"
}
start lidar bash -c 'source /opt/ros/humble/setup.bash; source ros2/lidar_ws/install/setup.bash; exec ros2/lidar_ws/install/lslidar_driver/lib/lslidar_driver/lslidar_driver_node --ros-args -r __ns:=/x10 -r __node:=lslidar_driver_node --params-file ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml'
start camera bash -c 'source /opt/ros/humble/setup.bash; source ros2/astra_ws/install/setup.bash; exec ros2 launch ros2/astra_preview/preview.launch.py enable_color:=true publish_previews:=false depth_width:=320 depth_height:=240 color_width:=320 color_height:=240 depth_align:=true color_depth_sync:=true pointcloud_decimation:=4'
source /opt/ros/humble/setup.bash
start map_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id map --child-frame-id base_footprint --ros-args -r __node:=static_semantic_map
start laser_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id base_footprint --child-frame-id laser --x .121 --z .22 --ros-args -r __node:=static_semantic_laser
start camera_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id base_footprint --child-frame-id camera_link --x .205 --z .15 --ros-args -r __node:=static_semantic_camera
start rgbd bash -c 'source /usr/local/miniconda3/etc/profile.d/conda.sh; conda activate ascend; export PYTHONNOUSERSITE=1; source /usr/local/Ascend/ascend-toolkit/set_env.sh; exec python -u vision/semantic_static_worker.py --mode rgbd --om models/om/8T/emsanet_sunrgbd_480x640.om --socket "$1/rgbd.sock"' worker "$d"
start radar bash -c 'source /usr/local/miniconda3/etc/profile.d/conda.sh; conda activate ascend; export PYTHONNOUSERSITE=1; source /usr/local/Ascend/ascend-toolkit/set_env.sh; exec python -u vision/semantic_static_worker.py --mode radar --om models/om/8T/dr_spaam.om --socket "$1/radar.sock"' worker "$d"
for i in $(seq 1 60); do
    if test -S "$d/rgbd.sock" && test -S "$d/radar.sock"; then break; fi
    sleep 1
done
test -S "$d/rgbd.sock" && test -S "$d/radar.sock" || { tail -10 "$d/rgbd.log" "$d/radar.log"; exit 1; }
start bridge bash -c 'source /opt/ros/humble/setup.bash; export PYTHONNOUSERSITE=1; exec /usr/bin/python3 -u ros2/src/ascend_r550_navigation/semantic_static_bridge.py --session "$1" --rgbd-hz .5 --radar-hz 1' bridge "$d"
echo "Sensor-only static perception started: $d"
