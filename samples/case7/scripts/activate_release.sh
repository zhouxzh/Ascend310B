#!/usr/bin/env bash
set -euo pipefail

case_dir="$(realpath -e "$(dirname "${BASH_SOURCE[0]}")/..")"
if [[ "$case_dir" == /home/HwHiAiUser/Ascend310B/samples/case7 && $# == 0 ]]; then
  cd "$case_dir"
  set +u
  source /usr/local/miniconda3/etc/profile.d/conda.sh
  conda activate ascend
  export PYTHONNOUSERSITE=1
  source /usr/local/Ascend/ascend-toolkit/set_env.sh
  set -u
  python scripts/download_models.py
  python scripts/download_models.py --check
  bash scripts/collect_system_status.sh
  exec bash scripts/run_smart_album_service.sh
fi

# Activate only a new version with verified, pre-staged model assets.
PROJECT=/home/HwHiAiUser/Documents/Ascend310
BASE_DIR="$(realpath -e "$2")"
RELEASE_DIR="$(realpath -e "$1")"
[[ "$BASE_DIR" =~ ^$PROJECT/deployments/case7/(8t|20t)$ ]] || exit 1
tier="${BASH_REMATCH[1]}"
[[ "$RELEASE_DIR" =~ ^$BASE_DIR/[[:alnum:]][[:alnum:]_.-]*$ ]] || exit 1
cd "$RELEASE_DIR"
[[ "$(realpath -e models)" == "$RELEASE_DIR/models" ]] || exit 1
ASSETS="$PROJECT/assets/case7/$tier/registry-9b7f875/models"
soc=Ascend310B4
if [[ "$tier" == 20t ]]; then
  soc=Ascend310B1
  ASSETS="$PROJECT/assets/case7/20t/album-b1/models"
  registry="$ASSETS/registry.json"
  [[ -f "$registry" && "$(realpath -e "$registry")" == "$registry" ]] || {
    echo "Missing native 20T registry: $registry" >&2
    exit 1
  }
  if [[ -e models/registry.json || -L models/registry.json ]]; then
    cmp "$registry" models/registry.json
  else
    cp "$registry" models/registry.json
  fi
fi
python3 - "$soc" <<'PY'
import json, sys
with open("models/registry.json", encoding="utf-8") as f:
    if json.load(f)["hardware"]["soc_version"] != sys.argv[1]:
        sys.exit("Registry SoC does not match deployment tier")
PY
for sub in om onnx tokenizers; do
  target="$ASSETS/$sub"
  [[ -d "$target" && "$(realpath -e "$target")" == "$target" ]] || exit 1
  if [[ -L "models/$sub" ]]; then
    [[ "$(realpath -e "models/$sub")" == "$target" ]] || exit 1
  else
    ln -sT "$target" "models/$sub"
  fi
done

bash scripts/collect_system_status.sh
bash scripts/run_smart_album_service.sh --root "$RELEASE_DIR"
for _ in {1..40}; do
  if curl -fsS --max-time 5 http://127.0.0.1:7860/api/health 2>/dev/null |
    python3 -c 'import json,sys; h=json.load(sys.stdin); sys.exit(h.get("status")!="ready" or h.get("backend")!="npu")' 2>/dev/null; then
    exit 0
  fi
  sleep 1
done
tail -40 docs/evidence/smart_album.log >&2
bash scripts/run_smart_album_service.sh --root "$RELEASE_DIR" --stop
exit 1
