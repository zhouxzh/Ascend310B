#!/usr/bin/env bash
# Download and extract the pinned ARM64 ROS 2 packages without modifying the OS.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
case_root="$(cd "$here/../../.." && pwd -P)"
test "$(uname -m)" = aarch64
test -f /opt/ros/humble/setup.bash
overlay="$case_root/ros2/external/rtabmap_humble"
test "$(realpath -m "$overlay")" = "$overlay"
mkdir -p "$overlay/debs" "$overlay/root"
touch "$overlay/COLCON_IGNORE"
mapfile -t packages < "$here/config/rtabmap_humble_packages.txt"
cd "$overlay/debs"
apt-get download "${packages[@]}"
sha256sum -- ./*.deb > "$overlay/package-sha256.txt"
for archive in ./*.deb; do
    dpkg-deb -x "$archive" "$overlay/root"
done
set +u
source /opt/ros/humble/setup.bash
set -u
prefix="$overlay/root/opt/ros/humble"
export AMENT_PREFIX_PATH="$prefix:${AMENT_PREFIX_PATH:-}"
export LD_LIBRARY_PATH="$prefix/lib:$prefix/lib/aarch64-linux-gnu:$overlay/root/usr/lib/aarch64-linux-gnu:${LD_LIBRARY_PATH:-}"
export PATH="$prefix/bin:$PATH"
for executable in "$prefix/lib/rtabmap_slam/rtabmap" "$prefix/lib/rtabmap_odom/rgbd_odometry" "$prefix/lib/rtabmap_sync/rgbd_sync"; do
    test -x "$executable"
    ldd "$executable" | tee "$overlay/$(basename "$executable").ldd"
    if grep -q 'not found' "$overlay/$(basename "$executable").ldd"; then
        echo "Unresolved RTAB-Map dependency" >&2
        exit 1
    fi
done
echo "RTAB-Map overlay ready: $prefix"
