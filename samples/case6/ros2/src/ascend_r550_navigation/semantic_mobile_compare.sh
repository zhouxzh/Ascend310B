#!/usr/bin/env bash
# Supervised model comparison with a shared RGB-D camera. Each new run is
# gated by an independent stationary scan.
set -euo pipefail
cd "$(dirname -- "$0")/../../.."
board_quick=0
if [[ ${1:-} == --board-quick-2m ]]; then
    board_quick=1
    export CASE6_MOBILE_STRIP=1 CASE6_MOBILE_QUICK_DEMO=1
    export CASE6_MOBILE_DESKTOP_MESH_HZ=0 CASE6_MOBILE_SEMANTIC_HZ=.125
    shift
fi
if [[ ${1:-} == --quick-2m ]]; then
    export CASE6_MOBILE_STRIP=1 CASE6_MOBILE_QUICK_DEMO=1
    export CASE6_MOBILE_DESKTOP_MESH_HZ="${CASE6_MOBILE_DESKTOP_MESH_HZ:-.75}"
    export CASE6_MOBILE_SEMANTIC_HZ="${CASE6_MOBILE_SEMANTIC_HZ:-.125}"
    shift
fi
navigation=(--sensor lidar --perception-rgbd)
geometry=(--perception-3d --depth-width 320 --octomap-resolution 0.05 --octomap-hz 0.25)
if [[ ${1:-} == --fusion ]]; then
    navigation=(--sensor fusion --semantic-navigation)
    geometry=(--depth-width 640 --octomap-resolution 0.05 --octomap-hz 0.25)
    shift
fi
if ((board_quick)); then
    navigation=(--sensor fusion --semantic-navigation)
    geometry=(--depth-width 320 --octomap-resolution 0.05 --octomap-hz 0.5)
fi
if [[ $# -eq 2 && $1 == --capture-origin ]]; then
    capture_only=1
elif [[ $# -ge 3 && $1 == --supervised ]]; then
    capture_only=0
else
    echo "Usage: $0 --capture-origin new-directory | [--quick-2m|--board-quick-2m] [--fusion] --supervised existing-directory model [model ...]"
    exit 2
fi
root="$2"; shift 2
case "$root" in docs/evidence/8T/driver/nav/*) ;; *) exit 2;; esac
if [[ "$root" == *..* || $(realpath -m "$root") != "$PWD/$root" ]]; then exit 2; fi
nav=ros2/src/ascend_r550_navigation
export PYTHONNOUSERSITE=1
reference() {
    env -i HOME="$HOME" PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 /bin/bash -ec \
      'source /opt/ros/humble/setup.bash; exec /usr/bin/python3 -B "$@"' reference "$nav/reference_lidar.py" "$@"
}
if [[ $capture_only == 1 ]]; then
    mkdir -p docs/evidence/8T/driver/nav
    mkdir -- "$root"
    reference capture "$root/lidar-origin.npz"
    exit 0
fi
test -f "$root/lidar-origin.npz" || exit 2
if [[ ${CASE6_MOBILE_QUICK_DEMO:-0} == 1 && ${CASE6_MOBILE_STRIP:-0} != 1 ]]; then
    echo "Quick demo requires the rear-wall strip" >&2
    exit 2
fi
origin_ok() {
    /usr/bin/python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); sys.exit(not (r["displacement_m"] <= .12 and abs(r["yaw_degrees"]) <= 8 and r["matched_fraction"] >= .7))' "$1"
}
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
set +u
source /usr/local/Ascend/ascend-toolkit/set_env.sh
set -u
desktop_mesh_hz=${CASE6_MOBILE_DESKTOP_MESH_HZ:-0}
if test "$desktop_mesh_hz" != 0; then
    geometry=(--desktop-mesh-hz "$desktop_mesh_hz" --depth-width 640)
fi
for model in "$@"; do
    case "$model" in
        none) ((board_quick)) || exit 2 ;;
        esanet|emsanet|dfnet|fdct|drow3|dr-spaam|pointnet|pointnet2) ;;
        *) exit 2 ;;
    esac
    if test -f "$root/PAUSE" || test -e "$root/$model.native.log"; then
        echo "Paused or existing run for $model; no new movement"
        exit 3
    fi
    if test -e "$root/$model-before.npz"; then
        previous=$(date +%Y%m%d-%H%M%S)
        for suffix in before.npz before.lidar.log origin-before.json; do
            if test -e "$root/$model-$suffix"; then mv "$root/$model-$suffix" "$root/$model-rejected-$previous-$suffix"; fi
        done
    fi
    reference capture "$root/$model-before.npz"
    reference estimate "$root/lidar-origin.npz" "$root/$model-before.npz" > "$root/$model-origin-before.json"
    if ! origin_ok "$root/$model-origin-before.json"; then
        echo "Start position outside comparison tolerance for $model"
        cat "$root/$model-origin-before.json"
        exit 3
    fi
    if test -f "$root/PAUSE"; then exit 3; fi
    exploration=(--explore-radius 2.5 --max-explore-goals 2)
    if ((board_quick)); then
        exploration=(--explore-strip .2 2 0 --quick-demo --explore-radius 2)
    elif test "${CASE6_MOBILE_STRIP:-0}" = 1; then
        reference wall "$root/$model-before.npz" > "$root/$model-strip.json"
        read -r rear front yaw < <(/usr/bin/python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["rear_m"],r["front_m"],r["yaw_degrees"])' "$root/$model-strip.json")
        exploration=(--explore-strip "$rear" "$front" "$yaw")
        if test "${CASE6_MOBILE_QUICK_DEMO:-0}" = 1; then exploration+=(--quick-demo --explore-radius 2); fi
        cat "$root/$model-strip.json"
    fi
    echo "Starting $model at checked origin"
    rc=0
    perception=(--rgb-preview --semantic-model "$model" --semantic-hz "${CASE6_MOBILE_SEMANTIC_HZ:-0.25}")
    if ((board_quick)); then
        navigation=(--sensor fusion)
        if [[ $model == none ]]; then
            perception=()
        else
            navigation+=(--semantic-navigation)
        fi
    fi
    python -Bu "$nav/native_room.py" "${navigation[@]}" "${perception[@]}" \
        --localization wheel-imu "${geometry[@]}" \
        "${exploration[@]}" --supervised 2>&1 | tee "$root/$model.native.log" || rc=$?
    session=$(sed -n 's#^/home/HwHiAiUser/Ascend310B/samples/case6/\(docs/evidence/8T/driver/nav/.*-native\)$#\1#p' "$root/$model.native.log" | head -1)
    printf '%s\t%s\t%s\n' "$model" "$session" "$rc" >> "$root/run-index.tsv"
    reference capture "$root/$model-after.npz"
    reference estimate "$root/$model-before.npz" "$root/$model-after.npz" > "$root/$model-return.json"
    reference estimate "$root/lidar-origin.npz" "$root/$model-after.npz" > "$root/$model-origin-after.json"
    echo "$model reference return:"
    cat "$root/$model-return.json"
    if test "$rc" -ne 0 || test -z "$session" || test -e "$session/RETURN" || ! origin_ok "$root/$model-origin-after.json"; then
        echo "Comparison paused after $model: check task outcome or reposition to the marked origin"
        exit 3
    fi
done
