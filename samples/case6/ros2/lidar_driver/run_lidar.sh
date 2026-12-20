#!/usr/bin/env bash
set -eo pipefail
case_dir="${1:-$HOME/Ascend310B/samples/case6}"
serial=/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0001-if00
config="$case_dir/ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml"
dds="$case_dir/ros2/astra_ws/dds/board.xml"
test -c "$serial"
test -r "$config"
test -r "$dds"
exec docker run --rm --init --name case6-m10p --network host \
  --device "$serial:$serial" \
  -e ROS_DOMAIN_ID=78 -e ROS_LOCALHOST_ONLY=0 \
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp -e CYCLONEDDS_URI=file:///config/board.xml \
  -v "$config:/config/lidar.yaml:ro" -v "$dds:/config/board.xml:ro" \
  case6-m10p:humble bash -c '
    source /opt/ros/humble/setup.bash
    source /ws/install/setup.bash
    exec ros2 run lslidar_driver lslidar_driver_node --ros-args \
      -r __ns:=/x10 -r __node:=lslidar_driver_node --params-file /config/lidar.yaml
  '
