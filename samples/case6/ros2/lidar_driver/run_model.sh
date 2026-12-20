#!/usr/bin/env bash
set -eo pipefail
case_dir="${1:-$HOME/Ascend310B/samples/case6}"
dds="$case_dir/ros2/astra_ws/dds/board.xml"
urdf="$case_dir/ros2/rviz/r550.urdf"
mkdir -p "$case_dir/docs/evidence/ros_model"
exec env -i HOME="$HOME" USER="$(id -un)" PATH=/usr/bin:/bin LANG=C.UTF-8 \
  PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=78 ROS_LOCALHOST_ONLY=0 \
  ROS_LOG_DIR="$case_dir/docs/evidence/ros_model" \
  RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$dds" \
  bash --noprofile --norc -c '
    source /opt/ros/humble/setup.bash
    exec ros2 run robot_state_publisher robot_state_publisher "$1" --ros-args -r __node:=r550_sensor_model
  ' _ "$urdf"
