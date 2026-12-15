#!/usr/bin/env bash
set -euo pipefail

SSH_TARGET=""
CASE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE_DIR="/home/HwHiAiUser/Ascend310B"
RELEASE_ID=""
APPLY=0
SSH_BIN="${CASE7_SSH_BIN:-ssh}"
SCP_BIN="${CASE7_SCP_BIN:-scp}"
SSH_CONNECT_TIMEOUT="${CASE7_SSH_CONNECT_TIMEOUT:-15}"
SSH_ARGS=(
  -o "BatchMode=yes"
  -o "ConnectTimeout=${SSH_CONNECT_TIMEOUT}"
  -o "ConnectionAttempts=1"
)
if [[ -n "${CASE7_SSH_IDENTITY:-}" ]]; then
  SSH_ARGS+=( -i "$CASE7_SSH_IDENTITY" )
fi
if [[ -n "${CASE7_SSH_KNOWN_HOSTS:-}" ]]; then
  SSH_ARGS+=( -o "UserKnownHostsFile=${CASE7_SSH_KNOWN_HOSTS}" )
fi

usage() {
  cat <<'EOF'
Usage: deploy_ascend8t.sh [options]

Options:
  --ssh-target USER@HOST  Required board target
  --remote-dir PATH       Default /home/HwHiAiUser/Ascend310B (8T and 20T)
  --release-id ID         Full Git commit, or legacy directory suffix for legacy roots
  CASE7_SSH_BIN=PATH       SSH executable (useful from WSL)
  CASE7_SCP_BIN=PATH       SCP executable (useful from WSL)
  CASE7_SSH_IDENTITY=PATH  Explicit private key
  CASE7_SSH_KNOWN_HOSTS=PATH  Explicit known-hosts file
  --apply                 Upload and activate; default is dry-run
  --dry-run                Print the scoped release without uploading (default)
  -h, --help              Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ssh-target) SSH_TARGET="${2:?missing value for --ssh-target}"; shift 2 ;;
    --remote-dir) REMOTE_DIR="${2:?missing value for --remote-dir}"; shift 2 ;;
    --release-id) RELEASE_ID="${2:?missing value for --release-id}"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    --dry-run) APPLY=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ! "$SSH_TARGET" =~ ^HwHiAiUser@[a-zA-Z0-9._-]+$ ]]; then
  echo "Specify --ssh-target HwHiAiUser@BOARD" >&2
  exit 1
fi
if [[ "$REMOTE_DIR" == /home/HwHiAiUser/Ascend310B ]]; then
  revision="${RELEASE_ID:-$(git -C "$CASE_ROOT" rev-parse HEAD)}"
  [[ "$revision" =~ ^[a-f0-9]{40}$ ]] || exit 1
  echo "$SSH_TARGET:$REMOTE_DIR/samples/case7 @ $revision"
  [[ "$APPLY" == 1 ]] || exit 0
  exec "$SSH_BIN" "${SSH_ARGS[@]}" "$SSH_TARGET" bash -s -- "$revision" <<'BOARD'
set -eo pipefail
root=/home/HwHiAiUser/Ascend310B
repo=https://github.com/zhouxzh/Ascend310B.git
[[ "$(realpath -m "$root")" == "$root" ]] || exit 1
if [[ ! -e "$root" ]]; then
  git clone --no-checkout "$repo" "$root"
  git -C "$root" checkout --detach "$1"
fi
cd "$root"
[[ "$(git remote get-url origin)" == "$repo" && "$(git rev-parse HEAD)" == "$1" &&
   -z "$(git status --porcelain)" ]] || { echo 'Check origin, commit and local changes first.' >&2; exit 1; }
cd samples/case7
[[ "$(pwd -P)" == "$root/samples/case7" && -f scripts/download_models.py ]] || exit 1
if ss -H -lnt 'sport = :7860' | grep -q .; then echo 'Port 7860 in use' >&2; exit 1; fi
exec bash scripts/activate_release.sh
BOARD
fi
RELEASE_ID="${RELEASE_ID:-$(date +%Y%m%d-%H%M%S)}"
if [[ ! "$REMOTE_DIR" =~ ^/home/HwHiAiUser/Documents/Ascend310/deployments/case7/(8t|20t)$ ]]; then
  echo "Invalid Case7 tier directory" >&2
  exit 1
fi
if [[ ! "$RELEASE_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
  echo "release id contains unsupported characters" >&2
  exit 1
fi

RELEASE_DIR="$REMOTE_DIR/$RELEASE_ID"
FILES=(
  models/README.md app.py candidate_manifest.json config.py embedding_backend.py epaper_album.py
  epaper_display.py feature_extractor.py model_registry.py photo_index.py
  admin_auth.py display_policy.py server_config.py device_registry.py
  smart_selector.py photoframe_push.py photoframe_provisioning.py prepare_models.py requirements.txt requirements-board.txt
  requirements-models.txt setup.sh README.md web/index.html web/style.css web/app.js
  atc_configs/mobileclip_s0_image_keep_dtype.cfg
  atc_configs/mobileclip_s0_image_precision/C0.keep_dtype.cfg
  atc_configs/mobileclip_s0_image_precision/C1.keep_dtype.cfg
  atc_configs/mobileclip_s0_image_precision/C2.keep_dtype.cfg
  atc_configs/mobileclip_s0_image_precision/C3.keep_dtype.cfg
  atc_configs/mobileclip_s0_image_precision/C4.keep_dtype.cfg
  scripts/deploy_ascend8t.sh scripts/activate_release.sh scripts/run_smart_album_service.sh
  scripts/launch_touchscreen_kiosk.sh scripts/collect_system_status.sh
  scripts/run_mobileclip_precision_sweep.py scripts/promote_mobileclip_precision_candidate.py
  scripts/rewrite_mobileclip_group_conv.py
  scripts/setup_photoframe_test.sh
  esp32/README.md esp32/patches/0001-case7-push-endpoint.patch
  scripts/prepare_coco_cn.py scripts/evaluate_coco_cn.py scripts/benchmark_case7.py
  tests/test_app_contract.py tests/test_benchmark_case7.py tests/test_coco_cn.py
  tests/test_embedding_manager.py tests/test_epaper_display.py tests/test_model_registry.py
  tests/test_photo_index.py tests/test_photo_storage.py tests/test_prepare_models.py tests/test_server_config.py
  tests/test_device_registry.py tests/test_photoframe_push.py tests/test_smart_selector.py tests/test_scheduler_push.py tests/test_server_api.py
  tests/test_photoframe_provisioning.py
  tests/test_admin_auth.py tests/test_display_policy.py
  tests/test_mobileclip_precision_sweep.py tests/test_precision_pipeline.py
  tests/test_mobileclip_precision_promotion.py tests/test_mobileclip_group_conv_rewrite.py
  docs/README.md docs/01-deployment-and-operation.md docs/02-photo-library-and-index.md
  docs/03-touchscreen-and-display.md docs/04-esp32-device-management.md
  docs/05-models-and-npu.md docs/06-api-reference.md
  docs/07-validation-and-troubleshooting.md
)

if [[ "$REMOTE_DIR" == */8t ]]; then
  FILES+=(models/registry.json)
else
  echo "20T requires a verified native registry and assets under assets/case7/20t/album-b1/models."
fi
for file in "${FILES[@]}"; do
  [[ -f "$CASE_ROOT/$file" ]] || { echo "deployment source is missing: $file" >&2; exit 1; }
done

echo "Offline debug bundle only. Pre-stage verified model assets on the target."
echo "Target: $SSH_TARGET:$RELEASE_DIR"
printf '  %s\n' "${FILES[@]}"
if [[ "$APPLY" != "1" ]]; then
  echo "Dry run only. Re-run with --apply to deploy."
  exit 0
fi

STAGE="$CASE_ROOT/../../tmp/case7-deploy"
mkdir -p "$STAGE"
ARCHIVE="$(mktemp "$STAGE/case7-${RELEASE_ID}.XXXXXX.tgz")"
cleanup() { rm -f "$ARCHIVE"; }
trap cleanup EXIT

tar -C "$CASE_ROOT" -czf "$ARCHIVE" -- "${FILES[@]}"
"$SSH_BIN" "${SSH_ARGS[@]}" "$SSH_TARGET" "test \"\$(realpath -m '$RELEASE_DIR')\" = '$RELEASE_DIR' && mkdir -p '$REMOTE_DIR' && mkdir '$RELEASE_DIR'"
"$SCP_BIN" "${SSH_ARGS[@]}" "$ARCHIVE" "$SSH_TARGET:$RELEASE_DIR/release.tgz"
"$SSH_BIN" "${SSH_ARGS[@]}" "$SSH_TARGET" "cd '$RELEASE_DIR' && tar -xzf release.tgz && rm -f release.tgz && chmod +x setup.sh scripts/*.sh && bash scripts/activate_release.sh '$RELEASE_DIR' '$REMOTE_DIR'"
echo "Deployed: http://${SSH_TARGET##*@}:7860"
