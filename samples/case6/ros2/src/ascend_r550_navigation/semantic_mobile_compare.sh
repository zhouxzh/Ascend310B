#!/usr/bin/env bash
# Supervised model comparison using laser-only navigation and the same RGB-D
# perception camera. Each new run is gated by an independent stationary scan.
set -euo pipefail
cd "$(dirname -- "$0")/../../.."
if test "$#" -lt 3 || test "$1" != --supervised; then
    echo "Usage: $0 --supervised existing-evidence-directory model [model ...]"
    exit 2
fi
root="$2"; shift 2
case "$root" in docs/evidence/8T/driver/nav/*) ;; *) exit 2;; esac
if [[ "$root" == *..* ]] || ! test -f "$root/lidar-origin.npz"; then exit 2; fi
nav=ros2/src/ascend_r550_navigation
export PYTHONNOUSERSITE=1
reference() {
    env -i HOME="$HOME" PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 /bin/bash -ec \
      'source /opt/ros/humble/setup.bash; exec /usr/bin/python3 -B "$@"' reference "$nav/reference_lidar.py" "$@"
}
origin_ok() {
    /usr/bin/python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); sys.exit(not (r["displacement_m"] <= .12 and abs(r["yaw_degrees"]) <= 8 and r["matched_fraction"] >= .7))' "$1"
}
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
set +u
source /usr/local/Ascend/ascend-toolkit/set_env.sh
set -u
for model in "$@"; do
    case "$model" in esanet|emsanet|dfnet|drow3|dr-spaam|pointnet|pointnet2) ;; *) exit 2;; esac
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
    echo "Starting $model at checked origin"
    rc=0
    python -Bu "$nav/native_room.py" --sensor lidar --perception-rgbd --perception-3d --rgb-preview \
        --localization wheel-imu --depth-width 320 --octomap-resolution 0.05 --octomap-hz 0.25 \
        --semantic-model "$model" --semantic-hz 0.25 \
        --explore-radius 2.5 --max-explore-goals 2 --supervised 2>&1 | tee "$root/$model.native.log" || rc=$?
    session=$(sed -n 's#^/home/HwHiAiUser/Ascend310B/samples/case6/\(docs/evidence/8T/driver/nav/.*-native\)$#\1#p' "$root/$model.native.log" | head -1)
    printf '%s\t%s\t%s\n' "$model" "$session" "$rc" >> "$root/run-index.tsv"
    reference capture "$root/$model-after.npz"
    reference estimate "$root/$model-before.npz" "$root/$model-after.npz" > "$root/$model-return.json"
    reference estimate "$root/lidar-origin.npz" "$root/$model-after.npz" > "$root/$model-origin-after.json"
    echo "$model reference return:"
    cat "$root/$model-return.json"
    if test "$rc" -ne 0 || ! origin_ok "$root/$model-origin-after.json"; then
        echo "Comparison paused after $model: check task outcome or reposition to the marked origin"
        exit 3
    fi
done
