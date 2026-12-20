#!/usr/bin/env bash
set -eo pipefail
model_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
case_dir="$(cd -- "$model_dir/../.." && pwd)"
mode=standard
show_rgb=0
live_semantic=0
if [[ "${1:-}" == "--semantic" ]]; then
  live_semantic=1
  shift
fi
if [[ "${1:-}" == "--hybrid" ]]; then
  mode=hybrid
  shift
fi
if [[ "${1:-}" == "--semantic-static" ]]; then
  mode=semantic-static
  shift
fi
if [[ "${1:-}" == "--rgb-preview" ]]; then
  show_rgb=1
  shift
fi
board="${1:?Usage: bash run_live.sh [--hybrid|--semantic-static|--semantic] user@board [ssh options]}"
shift

if [[ "$mode" == "hybrid" ]]; then
  host_out="${CASE6_HYBRID_OUTPUT_DIR:-$case_dir/docs/evidence/desktop-3d/$(date +%Y%m%d-%H%M%S)-hybrid}"
  mkdir -p "$host_out"
  echo "Hybrid desktop output: $host_out" >&2
  ssh -T -o BatchMode=yes "$@" "$board" \
    'cd ~/Ascend310B/samples/case6 && mkdir -p docs/evidence/ros_model && exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml" ROS_LOG_DIR="$PWD/docs/evidence/ros_model" bash -c "source /opt/ros/humble/setup.bash && exec nice -n 10 python3 -u - send"' \
    < "$model_dir/hybrid_relay.py" |
    docker run --pull=never --rm -i --init --name r550-live-rviz --network none \
      -e ROS_DOMAIN_ID=91 -e ROS_LOCALHOST_ONLY=1 \
      -e HYBRID_OUTPUT_DIR=/output \
      -e HYBRID_OCTOMAP_RES="${CASE6_HYBRID_RES:-0.025}" \
      -e HYBRID_DECIMATION="${CASE6_HYBRID_DECIMATION:-4}" \
      -e HYBRID_DEPTH_MIN_MM="${CASE6_HYBRID_MIN_MM:-400}" \
      -e HYBRID_DEPTH_MAX_MM="${CASE6_HYBRID_MAX_MM:-2000}" \
      -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
      -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro -v "$model_dir:/robot:ro" \
      -v "$host_out:/output" \
      -v "$model_dir/map_palette.frag:/opt/ros/humble/share/rviz_rendering/ogre_media/materials/glsl120/indexed_8bit_image.frag:ro" \
      smart-car:humble python3 -u /robot/hybrid_relay.py receive
  exit
fi

if [[ "$mode" == "semantic-static" ]]; then
  # Static perception uses the sensor-only domain 0. No motion command topics
  # or motor services are transferred through this read-only relay.
  ssh -T -o BatchMode=yes "$@" "$board" \
    'cd ~/Ascend310B/samples/case6 && mkdir -p docs/evidence/ros_model && exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=0 CASE6_STATIC_SEMANTIC=1 ROS_LOG_DIR="$PWD/docs/evidence/ros_model" bash -c "source /opt/ros/humble/setup.bash && exec nice -n 10 python3 -u - send"' \
    < "$model_dir/map_relay.py" |
    docker run --pull=never --rm -i --init --name r550-live-rviz --network none \
      -e ROS_DOMAIN_ID=91 -e ROS_LOCALHOST_ONLY=1 -e CASE6_STATIC_SEMANTIC=1 \
      -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
      -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro -v "$model_dir:/robot:ro" \
      -v "$model_dir/map_palette.frag:/opt/ros/humble/share/rviz_rendering/ogre_media/materials/glsl120/indexed_8bit_image.frag:ro" \
      smart-car:humble python3 -u /robot/map_relay.py receive
  exit
fi

# Native navigation runs on the board's loopback interface in domain 90.
ssh -T -o BatchMode=yes "$@" "$board" \
  'cd ~/Ascend310B/samples/case6 && mkdir -p docs/evidence/ros_model && exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml" ROS_LOG_DIR="$PWD/docs/evidence/ros_model" bash -c "source /opt/ros/humble/setup.bash && exec nice -n 10 python3 -u - send"' \
  < "$model_dir/map_relay.py" |
  docker run --pull=never --rm -i --init --name r550-live-rviz --network none \
    -e ROS_DOMAIN_ID=91 -e ROS_LOCALHOST_ONLY=1 \
    -e CASE6_SHOW_RGB="$show_rgb" -e CASE6_LIVE_SEMANTIC="$live_semantic" \
    -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
    -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro -v "$model_dir:/robot:ro" \
    -v "$model_dir/map_palette.frag:/opt/ros/humble/share/rviz_rendering/ogre_media/materials/glsl120/indexed_8bit_image.frag:ro" \
    smart-car:humble python3 -u /robot/map_relay.py receive
