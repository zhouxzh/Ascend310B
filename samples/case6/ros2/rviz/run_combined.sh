#!/usr/bin/env bash
set -eo pipefail
model_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
preview_dir="$(cd -- "$model_dir/../astra_preview" && pwd)"
exec docker run --rm --init --name case6-combined-rviz \
  -p 26910-26929:26910-26929/udp --shm-size=256m \
  -e ROS_DOMAIN_ID=78 -e ROS_LOCALHOST_ONLY=0 \
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
  -e CYCLONEDDS_URI=file:///viewer/docker.xml \
  -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro \
  -v "$preview_dir:/viewer:ro" -v "$model_dir:/robot:ro" \
  case6-astra-dds:humble rviz2 -d /robot/combined.rviz
