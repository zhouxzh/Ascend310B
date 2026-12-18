#!/usr/bin/env bash
set -euo pipefail
case_dir=$(cd "$(dirname "$0")/.." && pwd -P)
docker run --rm --network none --pull=never \
  --mount "type=bind,src=$case_dir/ros2/src/ascend_r550_driver,dst=/work/src/ascend_r550_driver,readonly" \
  -w /work -e ROS_LOCALHOST_ONLY=1 -e PYTHONNOUSERSITE=1 \
  osrf/ros:humble-desktop bash -ec '
    source /etc/os-release
    echo "$PRETTY_NAME / $ROS_DISTRO / $(uname -m)"
    test "$VERSION_ID" = 22.04 && test "$ROS_DISTRO" = humble || exit 1
    colcon build --base-paths src --cmake-args -DBUILD_TESTING=ON
    source install/setup.bash
    result=0
    colcon test --return-code-on-test-failure --event-handlers console_direct+ || result=$?
    colcon test-result --verbose
    exit "$result"
  '
