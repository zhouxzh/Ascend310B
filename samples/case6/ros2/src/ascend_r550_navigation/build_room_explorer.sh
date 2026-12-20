#!/usr/bin/env bash
# Isolated overlay of the pinned upstream package for supervised room mapping.
set -euo pipefail
here=$(realpath -e "$(dirname "$0")")
C=$(realpath -e "$here/../../..")
[[ "$C" == /home/HwHiAiUser/Ascend310B/samples/case6 ]]
rev=326cf8a0b487c34246bb8f3326afbcd69576dc60
base="$C/ros2/external/explore_326cf8a0"
repo="$base/src/m-explore-ros2"
[[ "$(git -C "$repo" rev-parse HEAD)" == "$rev" ]]
work="$C/ros2/external/room_explorer"
[[ "$(realpath -m "$work")" == "$work" ]]
mkdir -p "$work"
cd "$work"
touch COLCON_IGNORE
git -C "$repo" archive "$rev" explore LICENSE | tar -x
git apply --unidiff-zero "$here/room_explorer.patch"
install -m 0644 "$here/room_observation.hpp" explore/src/room_observation.hpp
env -i HOME="$HOME" PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 OPENBLAS_NUM_THREADS=1 \
    BASE="$base" CMAKE_BUILD_PARALLEL_LEVEL=1 bash -ec '
source /opt/ros/humble/setup.bash
source "$BASE/install/explore_lite_msgs/share/explore_lite_msgs/package.bash"
colcon build --executor sequential --base-paths explore --cmake-args -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
test -x install/explore_lite/lib/explore_lite/explore
'
