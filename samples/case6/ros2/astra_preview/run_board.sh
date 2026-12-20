#!/usr/bin/env bash
set -eo pipefail
preview_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
dds="$preview_dir/board.xml"
if [[ -f "$preview_dir/board.local.xml" ]]; then dds="$preview_dir/board.local.xml"; fi
if grep -Eq '192\.0\.2\.(10|20)' "$dds"; then
  echo '请复制 board.xml 为 board.local.xml，并填写实际局域网地址。' >&2
  exit 2
fi
astra_ws="${1:-$HOME/Ascend310B/samples/case6/ros2/astra_ws}"
if [ "$#" -gt 0 ]; then shift; fi
case_dir="$(cd -- "$preview_dir/../.." && pwd)"
log_dir="$case_dir/docs/evidence/astra-preview"
mkdir -p "$log_dir"
exec env -i HOME="$HOME" USER="$(id -un)" PATH=/usr/bin:/bin LANG=C.UTF-8 \
  PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=78 ROS_LOCALHOST_ONLY=0 \
  ROS_LOG_DIR="$log_dir" \
  RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$dds" \
  bash --noprofile --norc -c '
    source /opt/ros/humble/setup.bash
    source "$1/install/setup.bash"
    cd "$1"
    launch_file="$2/preview.launch.py"
    shift 2
    exec ros2 launch "$launch_file" "$@"
  ' _ "$astra_ws" "$preview_dir" "$@"
