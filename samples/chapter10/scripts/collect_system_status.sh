#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
[[ "$(pwd -P)" == /home/HwHiAiUser/Ascend310B/samples/chapter10 ]]
[[ "$CONDA_DEFAULT_ENV" == ascend && "$PYTHONNOUSERSITE" == 1 ]]
[[ "$(realpath -m docs/evidence)" == "$(pwd -P)/docs/evidence" ]]
mkdir -p docs/evidence
{
  date -Is
  uname -a
  git rev-parse HEAD 2>/dev/null || echo "离线调试目录，无 Git 提交"
  free -m
  df -h .
  npu-smi info
  head -n 3 /usr/local/Ascend/ascend-toolkit/latest/*-linux/ascend_toolkit_install.info
  python -c 'import sys, sysconfig, site, acl, cv2, numpy; print(sys.executable, sys.version, sysconfig.get_config_var("SOABI"), site.ENABLE_USER_SITE, acl.__file__, cv2.__version__, numpy.__version__)'
  v4l2-ctl --list-devices
} | tee "docs/evidence/system-$(date +%Y%m%d-%H%M%S).txt"
