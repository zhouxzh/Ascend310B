#!/usr/bin/env bash
# Fixed-duration, sensor-only comparison. The driver is never launched.
set -euo pipefail
cd "$(dirname -- "$0")/../../.."
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml"
if test "$#" -lt 2; then
    echo "Usage: $0 docs/evidence/8T/driver/nav/new-comparison seconds [models...]"
    exit 2
fi
root="$1"; seconds="$2"; shift 2
case "$root" in docs/evidence/8T/driver/nav/*) ;; *) exit 2;; esac
if test -e "$root" || [[ "$root" == *..* ]] || ! [[ "$seconds" =~ ^[1-9][0-9]*$ ]]; then exit 2; fi
if test "$#" = 0; then set -- esanet emsanet dfnet fdct drow3 dr-spaam pointnet pointnet2; fi
models=("$@")
for name in "${models[@]}"; do
    case "$name" in esanet|emsanet|dfnet|fdct|drow3|dr-spaam|pointnet|pointnet2) ;; *) exit 2;; esac
done
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
set +u
source /usr/local/Ascend/ascend-toolkit/set_env.sh
set -u
python -c 'import sys; sys.path.insert(0,"vision"); from semantic_models import model_path; from pathlib import Path; [print(model_path(Path.cwd(),name)) for name in sys.argv[1:]]' "${models[@]}"
mkdir -p "$root"
sensor_session="$root/${models[0]}"
current="$sensor_session"
stop_pidfile() {
    local file="$1" pid group=0
    test -f "$file" || return 0
    pid=$(cat "$file")
    if ! [[ "$pid" =~ ^[0-9]+$ ]]; then return 1; fi
    if test "$(basename "$file")" = camera.pid; then
        # The component may outlive ros2 launch. Its isolated session group
        # is owned by this invocation even after the launcher exits.
        group=1
        kill -INT -- "-$pid" 2>/dev/null || true
    elif test -r "/proc/$pid/cmdline"; then
        if test "$(ps -o pgid= -p "$pid" | tr -d ' ')" = "$pid"; then
            group=1
            kill -TERM -- "-$pid" 2>/dev/null || true
        else
            kill -TERM "$pid" 2>/dev/null || true
        fi
    fi
    if test "$group" = 1 || test -r "/proc/$pid/cmdline"; then
        for attempt in $(seq 1 15); do
            if test "$group" = 1; then
                if ! ps -eo pgid=,stat= | awk -v group="$pid" '$1==group && $2 !~ /^Z/ {found=1} END{exit !found}'; then mv "$file" "$file.stopped"; return 0; fi
                if test "$attempt" = 5; then kill -TERM -- "-$pid" 2>/dev/null || true; fi
                if test "$attempt" = 10; then
                    echo "Escalating owned process group $pid" >&2
                    kill -KILL -- "-$pid" 2>/dev/null || true
                fi
            elif ! kill -0 "$pid" 2>/dev/null || test "$(ps -o stat= -p "$pid" | cut -c1)" = Z; then mv "$file" "$file.stopped"; return 0; fi
            sleep 1
        done
        echo "Process did not exit: $file" >&2
        return 1
    fi
    mv "$file" "$file.stopped"
}
stop_model() {
    local failed=0
    stop_pidfile "$current/bridge.pid" || failed=1
    stop_pidfile "$current/rgbd.pid" || failed=1
    stop_pidfile "$current/radar.pid" || failed=1
    return "$failed"
}
cleanup() {
    local failed=0
    stop_model || failed=1
    for name in camera lidar map_tf laser_tf camera_tf; do
        stop_pidfile "$sensor_session/$name.pid" || failed=1
    done
    return "$failed"
}
trap 'cleanup || true' EXIT
trap 'exit 130' INT TERM
nav=ros2/src/ascend_r550_navigation
mesh_args=()
if test "${CASE6_STATIC_MESH_ONLY:-0}" = 1; then mesh_args+=(--mesh-only); fi
bash "$nav/semantic_static_start.sh" "$sensor_session" "${models[0]}"
for name in "${models[@]}"; do
    current="$root/$name"
    if test "$current" != "$sensor_session"; then
        mkdir "$current"
        case "$name" in drow3|dr-spaam) mode=radar; rgbd=0; radar=${CASE6_STATIC_RADAR_HZ:-1};; *) mode=rgbd; rgbd=${CASE6_STATIC_RGBD_HZ:-.25}; radar=0;; esac
        python -Bu vision/semantic_static_worker.py --model "$name" --socket "$current/$mode.sock" > "$current/$mode.log" 2>&1 &
        echo $! > "$current/$mode.pid"
        for _ in $(seq 1 45); do
            test -S "$current/$mode.sock" && break
            kill -0 "$(cat "$current/$mode.pid")" || break
            sleep 1
        done
        test -S "$current/$mode.sock"
        bash -c 'source /opt/ros/humble/setup.bash; export PYTHONNOUSERSITE=1; exec /usr/bin/python3 -Bu "$@"' bridge "$nav/semantic_static_bridge.py" --session "$current" --model "$name" --rgbd-hz "$rgbd" --radar-hz "$radar" --surface-hz "${CASE6_STATIC_SURFACE_HZ:-.25}" "${mesh_args[@]}" > "$current/bridge.log" 2>&1 &
        echo $! > "$current/bridge.pid"
        for sensor in camera lidar map_tf laser_tf camera_tf; do cp "$sensor_session/$sensor.pid" "$current/$sensor.pid"; done
    fi
    # Wait until a result, rather than timing one-time initialization.
    for _ in $(seq 1 30); do
        if test -f "$current/inference.jsonl" && grep -q '"timing_ms"' "$current/inference.jsonl"; then break; fi
        sleep 1
    done
    echo "Measuring $name for $seconds seconds"
    # Only this exact measurement window contributes to the summary.
    : > "$current/inference_window_start"
    if test -f "$current/inference.jsonl"; then wc -l < "$current/inference.jsonl" > "$current/inference_window_start"; else echo 0 > "$current/inference_window_start"; fi
    /usr/bin/python3 -Bu "$nav/semantic_static_resources.py" --session "$current" --seconds "$seconds" --phase "$name"
    stop_model
    if test -f "$current/inference.jsonl"; then
        tail -n +$(( $(cat "$current/inference_window_start") + 1 )) "$current/inference.jsonl" > "$current/inference_measured.jsonl"
    fi
done
python scripts/compare_semantic_runs.py "${models[@]/#/$root/}" > "$root/comparison.csv"
cat "$root/comparison.csv"
cleanup
trap - EXIT
