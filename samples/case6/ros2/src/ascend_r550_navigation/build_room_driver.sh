#!/usr/bin/env bash
set -euo pipefail
C="$(cd "$(dirname "$0")/../../.." && pwd -P)"
cd "$C"
test "$C" = /home/HwHiAiUser/Ascend310B/samples/case6
if fuser /dev/wheeltec_controller >/dev/null 2>&1; then
    echo "Controller busy" >&2
    exit 1
fi
D="$C/ros2/external/room_driver"
test "$(realpath -m "$D")" = "$D"
mkdir -p "$D/ros"
touch "$D/COLCON_IGNORE"
env -i HOME="$HOME" PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=94 ROS_LOG_DIR="$D/ros" D="$D" bash -ec '
source /opt/ros/humble/setup.bash
cmake -S ros2/src/ascend_r550_driver -B "$D/build" -DCMAKE_BUILD_TYPE=RelWithDebInfo \
    -DCMAKE_INSTALL_PREFIX="$D/install" -DBUILD_TESTING=ON
cmake --build "$D/build" -j1
ctest --test-dir "$D/build" --output-on-failure
cmake --install "$D/build"
sha256sum "$D/install/lib/ascend_r550_driver/r550_driver"
'
