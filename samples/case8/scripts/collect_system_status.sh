#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
[[ "$(pwd -P)" == /home/HwHiAiUser/Ascend310B/samples/case8 ||
   "$(pwd -P)" =~ ^/home/HwHiAiUser/Documents/Ascend310/(workspaces/case8/[^/]+|deployments/case8/(8t|20t)/[^/]+)$ ]]
[[ "$(realpath -m docs/evidence)" == "$(pwd -P)/docs/evidence" ]]
[[ "$CONDA_DEFAULT_ENV" == ascend && "$PYTHONNOUSERSITE" == 1 ]]
mkdir -p docs/evidence
{
  date -Is
  uname -a
  free -m
  df -h .
  npu-smi info
  head -n 3 /usr/local/Ascend/ascend-toolkit/latest/*-linux/ascend_toolkit_install.info
  python -c 'import sys, site, acl, cv2, numpy, aiortc, av, aiohttp;print(sys.executable, sys.version, site.ENABLE_USER_SITE, acl.__file__, cv2.__version__, numpy.__version__, aiortc.__version__, av.__version__, aiohttp.__version__)'
  v4l2-ctl --list-devices || true
} | tee "docs/evidence/system-$(date +%Y%m%d-%H%M%S).txt"
