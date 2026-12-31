#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  bash tools/convert_aipp_resnet18.sh [options]

Options:
  --onnx PATH        Input ONNX model. Default: model/resnet18_tiny_imagenet.onnx
  --aipp-cfg PATH    Static AIPP config. Default: model/resnet18_rgb_static_aipp.cfg
  --plain            Convert the ordinary NCHW OM without AIPP
  --output PREFIX    Override the default model/resnet18_tiny_imagenet[_aipp] output
  --soc VERSION      Override the SoC detected from npu-smi (Ascend310B1/Ascend310B4)
  -h, --help         Show this help.

Run this script on Ascend 310B after sourcing CANN set_env.sh.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHAPTER_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

ONNX="${CHAPTER_DIR}/model/resnet18_tiny_imagenet.onnx"
AIPP_CFG="${CHAPTER_DIR}/model/resnet18_rgb_static_aipp.cfg"
OUTPUT=""
SOC_VERSION="${SOC_VERSION:-}"
USE_AIPP=true

while [[ $# -gt 0 ]]; do
  case "$1" in
    --onnx)
      ONNX="$2"
      shift 2
      ;;
    --aipp-cfg)
      AIPP_CFG="$2"
      shift 2
      ;;
    --plain)
      USE_AIPP=false
      shift
      ;;
    --output)
      OUTPUT="$2"
      shift 2
      ;;
    --soc)
      SOC_VERSION="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v atc >/dev/null 2>&1; then
  echo "atc not found. Source CANN set_env.sh first, for example:" >&2
  echo "  source /usr/local/Ascend/ascend-toolkit/set_env.sh" >&2
  exit 1
fi

if [[ ! -f "${ONNX}" ]]; then
  echo "ONNX model not found: ${ONNX}" >&2
  echo "Run: python3 tools/download_model.py --all" >&2
  exit 1
fi

if "$USE_AIPP" && [[ ! -f "${AIPP_CFG}" ]]; then
  echo "AIPP config not found: ${AIPP_CFG}" >&2
  exit 1
fi

if [[ -z "$SOC_VERSION" ]]; then
  SOC_VERSION=$(PYTHONPATH="${CHAPTER_DIR}/..${PYTHONPATH:+:$PYTHONPATH}" python -c \
    'from common.case_assets import detect_tier; print({"8T": "Ascend310B4", "20T": "Ascend310B1"}[detect_tier()])')
fi

case "$SOC_VERSION" in
  Ascend310B1|Ascend310B4) ;;
  *) echo "Invalid 310B SoC: $SOC_VERSION" >&2; exit 2 ;;
esac

atc_options=()
if "$USE_AIPP"; then
  OUTPUT=${OUTPUT:-"${CHAPTER_DIR}/model/resnet18_tiny_imagenet_aipp"}
  atc_options+=("--insert_op_conf=${AIPP_CFG}")
else
  OUTPUT=${OUTPUT:-"${CHAPTER_DIR}/model/resnet18_tiny_imagenet"}
fi

export TE_PARALLEL_COMPILER=${TE_PARALLEL_COMPILER:-1}
export MAX_COMPILE_CORE_NUMBER=${MAX_COMPILE_CORE_NUMBER:-1}

if [[ "${OUTPUT}" == *.om ]]; then
  OUTPUT="${OUTPUT%.om}"
fi
mkdir -p "$(dirname "${OUTPUT}")"

echo "ATC ResNet18 conversion (AIPP: $USE_AIPP)"
echo "  onnx:     ${ONNX}"
echo "  output:   ${OUTPUT}.om"
echo "  soc:      ${SOC_VERSION}"

atc \
  --model="${ONNX}" \
  --framework=5 \
  --output="${OUTPUT}" \
  --soc_version="${SOC_VERSION}" \
  "${atc_options[@]}"

test -s "${OUTPUT}.om"
sha256sum "${OUTPUT}.om"
