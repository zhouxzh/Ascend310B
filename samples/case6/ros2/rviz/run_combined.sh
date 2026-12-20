#!/usr/bin/env bash
set -eo pipefail
model_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
preview_dir="$(cd -- "$model_dir/../astra_preview" && pwd)"
dds="$preview_dir/docker.xml"
if [[ -f "$preview_dir/docker.local.xml" ]]; then dds="$preview_dir/docker.local.xml"; fi
if grep -Eq '192\.0\.2\.(10|20)' "$dds"; then
  echo '请复制 docker.xml 为 docker.local.xml，并填写实际局域网地址。' >&2
  exit 2
fi
exec docker run --pull=never --rm --init --name smart-car-combined-rviz \
  -p 26910-26929:26910-26929/udp --shm-size=256m \
  -e ROS_DOMAIN_ID=78 -e ROS_LOCALHOST_ONLY=0 \
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
  -e CYCLONEDDS_URI=file:///tmp/case6-dds.xml \
  -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro \
  -v "$preview_dir:/viewer:ro" -v "$model_dir:/robot:ro" \
  -v "$dds:/tmp/case6-dds.xml:ro" \
  smart-car:humble rviz2 -d /robot/combined.rviz
