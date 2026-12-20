#!/usr/bin/env bash
# Sensor-only session for the parked R550. Never launches the motor driver.
set -e
cd "$(dirname -- "$0")/../../.."
if test "$#" -lt 1 || test "$#" -gt 2; then echo "Usage: $0 new-evidence-directory [model]"; exit 1; fi
d="$1"
model=${2:-}
case "$model" in
    '') rgbd=1; radar=1 ;;
    esanet|emsanet|dfnet|pointnet|pointnet2) rgbd=1; radar=0 ;;
    drow3|dr-spaam) rgbd=0; radar=1 ;;
    *) echo "Unknown model: $model"; exit 1 ;;
esac
case "$d" in docs/evidence/8T/driver/nav/*) ;; *) echo "Invalid evidence path"; exit 1;; esac
if test -e "$d"; then echo "Choose a fresh session directory"; exit 1; fi
if pgrep -f '^([^ ]*/)?r550_driver([[:space:]]|$)|^([^ ]*/)?python[0-9.]*[[:space:]].*(native_room.py|semantic_static_worker.py|semantic_static_bridge.py)|^([^ ]*/)?lslidar_driver_node([[:space:]]|$)|^([^ ]*/)?component_container_mt[[:space:]].*astra_camera_container' >/dev/null; then
    echo "An existing motion or perception session is active; stop it first"; exit 1
fi
mkdir -p "$d"; chmod 700 "$d"
(source /usr/local/miniconda3/etc/profile.d/conda.sh; conda activate ascend; export PYTHONNOUSERSITE=1;
python -c 'import sys; sys.path.insert(0,"vision"); from semantic_models import model_path; from pathlib import Path; [print(model_path(Path.cwd(), name)) for name in (sys.argv[1:2] if sys.argv[1] else ("emsanet","dr-spaam"))]' "$model")
cleanup_failure() {
    for file in "$d"/*.pid; do
        test -f "$file" || continue
        pid=$(cat "$file")
        kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    done
}
trap cleanup_failure ERR
start() {
    local name=$1; shift
    nohup setsid "$@" > "$d/$name.log" 2>&1 < /dev/null &
    echo "$!" > "$d/$name.pid"
}
start lidar bash -c 'source /opt/ros/humble/setup.bash; source ros2/lidar_ws/install/setup.bash; exec ros2/lidar_ws/install/lslidar_driver/lib/lslidar_driver/lslidar_driver_node --ros-args -r __ns:=/x10 -r __node:=lslidar_driver_node --params-file ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml'
start camera bash -c 'source /opt/ros/humble/setup.bash; source ros2/astra_ws/install/setup.bash; exec ros2 launch ros2/astra_preview/preview.launch.py enable_color:=true publish_previews:=false depth_width:=320 depth_height:=240 color_width:=320 color_height:=240 depth_align:=true color_depth_sync:=true pointcloud_decimation:=4'
source /opt/ros/humble/setup.bash
start map_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id map --child-frame-id base_footprint --ros-args -r __node:=static_semantic_map
start laser_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id base_footprint --child-frame-id laser --x .121 --z .22 --ros-args -r __node:=static_semantic_laser
start camera_tf /opt/ros/humble/lib/tf2_ros/static_transform_publisher --frame-id base_footprint --child-frame-id camera_link --x .205 --z .15 --ros-args -r __node:=static_semantic_camera
start_worker() {
    start "$1" bash -c 'source /usr/local/miniconda3/etc/profile.d/conda.sh; conda activate ascend; export PYTHONNOUSERSITE=1; source /usr/local/Ascend/ascend-toolkit/set_env.sh; exec python -u vision/semantic_static_worker.py --model "$1" --socket "$2"' worker "$2" "$d/$1.sock"
}
if test "$rgbd" = 1; then start_worker rgbd "${model:-emsanet}"; fi
if test "$radar" = 1; then start_worker radar "${model:-dr-spaam}"; fi
ready() { { test "$rgbd" = 0 || test -S "$d/rgbd.sock"; } && { test "$radar" = 0 || test -S "$d/radar.sock"; }; }
for i in $(seq 1 60); do
    if ready; then break; fi
    sleep 1
done
if ! ready; then cleanup_failure; echo 'model worker not ready'; exit 1; fi
start bridge bash -c 'source /opt/ros/humble/setup.bash; export PYTHONNOUSERSITE=1; args=(); if test -n "$4"; then args+=(--model "$4"); fi; exec /usr/bin/python3 -u ros2/src/ascend_r550_navigation/semantic_static_bridge.py --session "$1" --rgbd-hz "$2" --radar-hz "$3" "${args[@]}"' bridge "$d" "$(test "$rgbd" = 1 && echo .5 || echo 0)" "$radar" "$model"
trap - ERR
echo "Sensor-only static perception started: $d"
