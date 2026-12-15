#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMG_SIZE="${IMG_SIZE:-640}"

usage() {
  cat <<'EOF'
Usage:
  bash scripts/atc_convert.sh
  bash scripts/atc_convert.sh <model.onnx> [output_prefix]

Without arguments, converts every models/onnx/*.onnx file to a same-name .om file.

Examples:
  SOC_VERSION=Ascend310B4 bash scripts/atc_convert.sh
  SOC_VERSION=Ascend310B4 bash scripts/atc_convert.sh models/onnx/YOLOv10n_gestures.onnx
EOF
}

read_metadata() {
  local metadata="$1"

  python3 - "${metadata}" <<'PY'
import json
import sys

with open(sys.argv[1], "r", encoding="utf-8") as f:
    metadata = json.load(f)

input_shapes = metadata.get("input_shapes") or {}
inputs = metadata.get("inputs") or list(input_shapes)
if not inputs:
    raise SystemExit("metadata has no inputs")

name = inputs[0]
shape = input_shapes.get(name)
if not shape:
    raise SystemExit(f"metadata has no shape for input {name!r}")
if len(shape) != 4:
    raise SystemExit(f"expected NCHW rank-4 input, got {shape}")

print(name)
print(",".join(str(dim) for dim in shape))
PY
}

convert_one() {
  local onnx_model="$1"
  local name="${onnx_model##*/}"
  local output_prefix="${2:-${out}/${name%.onnx}}"
  output_prefix="${output_prefix%.om}"
  if [[ -e "${output_prefix}.om" || -L "${output_prefix}.om" ]]; then
    echo "[ATC] 已有同名输出，请换用新目录: ${output_prefix}.om" >&2
    return 1
  fi

  local metadata="${METADATA:-${ROOT}/models/metadata/${name%.onnx}_metadata.json}"
  local metadata_input_name=""
  local metadata_input_shape=""
  local metadata_output=""

  if [[ ! -f "${onnx_model}" ]]; then
    echo "[ATC] ERROR: ONNX model not found: ${onnx_model}" >&2
    return 1
  fi

  if [[ -f "${metadata}" ]]; then
    metadata_output="$(read_metadata "${metadata}")"
    metadata_input_name="$(sed -n '1p' <<<"${metadata_output}")"
    metadata_input_shape="$(sed -n '2p' <<<"${metadata_output}")"
  fi

  local input_name="${INPUT_NAME:-${metadata_input_name:-images}}"
  local input_dims="${INPUT_DIMS:-${metadata_input_shape:-1,3,${IMG_SIZE},${IMG_SIZE}}}"

  echo "[ATC] model:       ${onnx_model}"
  echo "[ATC] output:      ${output_prefix}.om"
  echo "[ATC] soc_version: ${SOC_VERSION}"
  echo "[ATC] input_shape: ${input_name}:${input_dims}"

  atc \
    --framework=5 \
    --model="${onnx_model}" \
    --output="${output_prefix}" \
    --input_format=NCHW \
    --input_shape="${input_name}:${input_dims}" \
    --soc_version="${SOC_VERSION}"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ -z "${SOC_VERSION:-}" ]]; then
  tier="$(cd "$ROOT/.." && python -c 'from common.case_assets import detect_tier; print(detect_tier())')"
  if [[ "$tier" == 8T ]]; then SOC_VERSION=Ascend310B4; else SOC_VERSION=Ascend310B1; fi
fi
case "$SOC_VERSION" in
  Ascend310B4) tier=8T ;;
  Ascend310B1) tier=20T ;;
  *) echo "Unknown SoC: $SOC_VERSION" >&2; exit 1 ;;
esac
out="$ROOT/models/om/$tier"
mkdir -p "$out"
if [[ $# -eq 0 ]]; then
  shopt -s nullglob
  onnx_models=("$ROOT"/models/onnx/*.onnx)
  shopt -u nullglob

  if [[ ${#onnx_models[@]} -eq 0 ]]; then
    echo "[ATC] ERROR: no ONNX models found under models/" >&2
    exit 1
  fi

  for onnx_model in "${onnx_models[@]}"; do
    convert_one "${onnx_model}"
  done
  exit 0
fi

if [[ $# -gt 2 ]]; then
  usage >&2
  exit 1
fi

convert_one "$1" "${2:-}"
