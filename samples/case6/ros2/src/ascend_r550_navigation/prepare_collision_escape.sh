#!/usr/bin/env bash
# Build the pinned Humble collision monitor with directional reverse recovery.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
case_root="$(cd "$here/../../.." && pwd -P)"
overlay="$case_root/ros2/external/nav2_collision_escape"
revision=a097086719c88f781aa59788eca29ac6ca5e56db
mkdir -p "$overlay"
touch "$overlay/COLCON_IGNORE"
cd "$overlay"
if [ ! -d source/nav2_collision_monitor ]; then
    if [ -f nav2_collision_monitor-source.tar ]; then
        echo '7d06da24e1287cf42256fab8ebfd2d4e620cd2fed18975fe031c41279e97ceb5  nav2_collision_monitor-source.tar' | sha256sum -c -
        mkdir -p source
        tar -xf nav2_collision_monitor-source.tar -C source
    else
        git clone --depth 1 --branch 1.1.20 --filter=blob:none --sparse https://github.com/ros-navigation/navigation2.git source
        git -C source sparse-checkout set nav2_collision_monitor
    fi
fi
if [ -d source/.git ]; then
    test "$(git -C source rev-parse HEAD)" = "$revision"
fi
cd source
patch="$here/collision_monitor_reverse_escape.patch"
if git apply --check "$patch"; then
    git apply "$patch"
else
    git apply --reverse --check "$patch"
fi
source /opt/ros/humble/setup.bash
cmake -S nav2_collision_monitor -B "$overlay/build" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$overlay/install" -DBUILD_TESTING=ON
cmake --build "$overlay/build" --parallel 1 --target collision_monitor polygons_test
ctest --test-dir "$overlay/build" --output-on-failure -R '^polygons_test$'
cmake --install "$overlay/build"
export LD_LIBRARY_PATH="$overlay/install/lib:${LD_LIBRARY_PATH:-}"
ldd "$overlay/install/lib/nav2_collision_monitor/collision_monitor" | tee "$overlay/collision_monitor.ldd"
grep -F "$overlay/install/lib/libcollision_monitor_core.so" "$overlay/collision_monitor.ldd"
printf '%s\n' "$revision" > "$overlay/source-revision.txt"
sha256sum "$patch" > "$overlay/patch-sha256.txt"
