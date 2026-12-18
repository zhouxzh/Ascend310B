#!/usr/bin/env bash
# Build a pinned Humble overlay without changing the system ROS installation.
set -eo pipefail
revision=326cf8a0b487c34246bb8f3326afbcd69576dc60
url=https://github.com/robo-friends/m-explore-ros2.git
case_dir=$(realpath -e "$(dirname "$0")/../../..")
[[ "$case_dir" == /home/HwHiAiUser/Ascend310B/samples/case6 ]]
workspace="$case_dir/ros2/external/explore_${revision:0:8}"
[[ "$(realpath -m "$workspace")" == "$workspace" ]]
mkdir -p "$workspace/src"
cd "$workspace"
touch COLCON_IGNORE
repo=src/m-explore-ros2
if [[ ! -e "$repo" ]]; then
    git init -q "$repo"
    git -C "$repo" remote add origin "$url"
fi
[[ "$(git -C "$repo" remote get-url origin)" == "$url" ]]
[[ -z "$(git -C "$repo" status --porcelain)" ]]
if ! git -C "$repo" rev-parse --verify HEAD >/dev/null 2>&1; then
    git -C "$repo" fetch --depth 1 origin "$revision"
    git -C "$repo" checkout --detach "$revision"
fi
[[ "$(git -C "$repo" rev-parse HEAD)" == "$revision" ]]
env -i HOME="$HOME" PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 OPENBLAS_NUM_THREADS=1 \
    CMAKE_BUILD_PARALLEL_LEVEL=2 bash -ec '
    source /opt/ros/humble/setup.bash
    colcon build --executor sequential --base-paths src/m-explore-ros2/explore_lite_msgs \
        src/m-explore-ros2/explore --cmake-args -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
    source install/local_setup.bash
    ros2 pkg executables explore_lite
    '
