#!/usr/bin/env bash
# Stationary SLAM with a separate map frame; no drivetrain or navigation.
set -e
cd "$(dirname -- "$0")/../../.."
if test "$#" -ne 1; then echo "Pass the existing static session directory"; exit 1; fi
d="$1"
case "$d" in docs/evidence/8T/driver/nav/*) ;; *) exit 1;; esac
test -f "$d/bridge.pid" && test -f "$d/map_tf.pid"
if test -f "$d/live_slam.pid" && kill -0 "$(cat "$d/live_slam.pid")" 2>/dev/null; then
    echo "Live SLAM already running"; exit 1
fi
source /opt/ros/humble/setup.bash
export PYTHONNOUSERSITE=1
nohup /opt/ros/humble/lib/slam_toolbox/async_slam_toolbox_node --ros-args \
    --params-file /opt/ros/humble/share/slam_toolbox/config/mapper_params_online_async.yaml \
    -p use_sim_time:=false -p map_frame:=live_slam_map -p odom_frame:=map \
    -p base_frame:=base_footprint -p scan_topic:=/scan -p map_update_interval:=1.0 \
    -p resolution:=0.04 -p max_laser_range:=6.0 -p min_laser_range:=0.15 \
    -p minimum_travel_distance:=0.06 -p minimum_travel_heading:=0.1 \
    -p min_pass_through:=1 -p enable_interactive_mode:=false \
    -r /map:=/perception/live_slam_grid > "$d/live_slam.log" 2>&1 < /dev/null &
echo "$!" > "$d/live_slam.pid"
echo "Live SLAM started with empty map and stationary sensor TF."
