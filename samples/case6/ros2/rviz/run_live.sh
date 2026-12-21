#!/usr/bin/env bash
set -eo pipefail
model_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
case_dir="$(cd -- "$model_dir/../.." && pwd)"
mode=standard
show_rgb=0
live_semantic=0
mesh=0
if [[ "${1:-}" == "--quick-2m" ]]; then
  shift
  export CASE6_MESH_RESOLUTION="${CASE6_MESH_RESOLUTION:-.02}" CASE6_MESH_DEPTH_STRIDE=1
  export CASE6_MESH_UPDATE_SECONDS="${CASE6_MESH_UPDATE_SECONDS:-3}"
  export CASE6_MESH_MIN_DEPTH_MM=400 CASE6_MESH_MAX_DEPTH_MM=2000
  set -- --semantic --mesh --rgb-preview "$@"
fi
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
if [[ "${1:-}" == "--mesh" ]]; then
  mesh=1
  live_semantic=1
  shift
fi
if [[ "${1:-}" == "--rgb-preview" ]]; then
  show_rgb=1
  shift
fi
profile=default
if [[ "$mesh" == 1 ]]; then profile=auto; fi
if [[ "${1:-}" == "--profile" ]]; then
  profile="${2:?Missing RViz profile}"
  shift 2
fi
case "$profile" in
  default|lidar|rgbd|board-semantic) [[ "$mesh" == 0 ]] || { echo 'Choose a model profile or auto for --mesh' >&2; exit 2; } ;;
  auto|esanet|emsanet|dfnet|fdct|drow3|dr-spaam|pointnet|pointnet2)
    [[ "$mesh" == 1 ]] || { echo 'Model profiles require --mesh' >&2; exit 2; } ;;
  *) echo "Unknown RViz profile: $profile" >&2; exit 2;;
esac
board="${1:?Usage: bash run_live.sh [--quick-2m|--hybrid|--semantic-static|--semantic] [--mesh] [--rgb-preview] [--profile NAME] user@board [ssh options]}"
shift

image=smart-car:humble
mesh_args=()
graphics_args=(-e LIBGL_ALWAYS_SOFTWARE=1)
if [[ "$mesh" == 1 ]]; then
  image=smart-car:humble-mesh
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    echo "Build the mesh image first: docker build -f $model_dir/Dockerfile.mesh -t $image $model_dir" >&2
    exit 1
  fi
  mesh_out="${CASE6_MESH_OUTPUT_DIR:-$case_dir/outputs/mesh/$(date +%Y%m%d-%H%M%S)}"
  mkdir -p "$mesh_out"
  echo "Mesh output: $mesh_out" >&2
  mesh_args=(-e CASE6_MESH=1 -e CASE6_MESH_OUTPUT_DIR=/mesh_output -e OMP_NUM_THREADS=4
    -e CASE6_MESH_STATIC_BACKGROUND="${CASE6_MESH_STATIC_BACKGROUND:-1}"
    -e CASE6_MESH_DISPLAY_TRIANGLES="${CASE6_MESH_DISPLAY_TRIANGLES:-16000}"
    -e CASE6_MESH_RESOLUTION="${CASE6_MESH_RESOLUTION:-.015}"
    -e CASE6_MESH_UPDATE_SECONDS="${CASE6_MESH_UPDATE_SECONDS:-2}"
    -e CASE6_MESH_DEPTH_STRIDE="${CASE6_MESH_DEPTH_STRIDE:-2}"
    -e CASE6_MESH_MIN_DEPTH_MM="${CASE6_MESH_MIN_DEPTH_MM:-200}"
    -e CASE6_MESH_MAX_DEPTH_MM="${CASE6_MESH_MAX_DEPTH_MM:-4000}"
    -v "$mesh_out:/mesh_output")
  if [[ "${CASE6_GPU_RENDER:-0}" == 1 && -c /dev/dxg && -d /usr/lib/wsl/lib && -d /usr/lib/wsl/drivers ]]; then
    graphics_args=(--device /dev/dxg -v /usr/lib/wsl/lib:/usr/lib/wsl/lib:ro -v /usr/lib/wsl/drivers:/usr/lib/wsl/drivers:ro
      -e GALLIUM_DRIVER=d3d12 -e LD_LIBRARY_PATH=/usr/lib/wsl/lib)
  fi
fi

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
      -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 "${graphics_args[@]}" \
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
    'cd ~/Ascend310B/samples/case6 && mkdir -p docs/evidence/ros_model && exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml" CASE6_STATIC_SEMANTIC=1 CASE6_MESH='"$mesh"' CASE6_RVIZ_PROFILE='"$profile"' ROS_LOG_DIR="$PWD/docs/evidence/ros_model" bash -c "source /opt/ros/humble/setup.bash && exec nice -n 10 python3 -u - send"' \
    < "$model_dir/map_relay.py" |
    docker run --pull=never --rm -i --init --name r550-live-rviz --network none \
      -e ROS_DOMAIN_ID=91 -e ROS_LOCALHOST_ONLY=1 -e CASE6_STATIC_SEMANTIC=1 -e CASE6_SHOW_RGB="$show_rgb" -e CASE6_RVIZ_PROFILE="$profile" \
      -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 "${graphics_args[@]}" \
      -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro -v "$model_dir:/robot:ro" \
      -v "$model_dir/map_palette.frag:/opt/ros/humble/share/rviz_rendering/ogre_media/materials/glsl120/indexed_8bit_image.frag:ro" \
      "${mesh_args[@]}" "$image" python3 -u /robot/map_relay.py receive
  exit
fi

# Native navigation runs on the board's loopback interface in domain 90.
ssh -T -o BatchMode=yes "$@" "$board" \
  'cd ~/Ascend310B/samples/case6 && mkdir -p docs/evidence/ros_model && exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1 CASE6_MESH='"$mesh"' CASE6_RVIZ_PROFILE='"$profile"' RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml" ROS_LOG_DIR="$PWD/docs/evidence/ros_model" bash -c "source /opt/ros/humble/setup.bash && exec nice -n 10 python3 -u - send"' \
  < "$model_dir/map_relay.py" |
  docker run --pull=never --rm -i --init --name r550-live-rviz --network none \
    -e ROS_DOMAIN_ID=91 -e ROS_LOCALHOST_ONLY=1 \
    -e CASE6_SHOW_RGB="$show_rgb" -e CASE6_LIVE_SEMANTIC="$live_semantic" -e CASE6_RVIZ_PROFILE="$profile" \
    -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 "${graphics_args[@]}" \
    -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro -v "$model_dir:/robot:ro" \
    -v "$model_dir/map_palette.frag:/opt/ros/humble/share/rviz_rendering/ogre_media/materials/glsl120/indexed_8bit_image.frag:ro" \
    "${mesh_args[@]}" "$image" python3 -u /robot/map_relay.py receive
