#!/usr/bin/env bash
set -eo pipefail
script_path=$(realpath -e -- "${BASH_SOURCE[0]}")
cd -P -- "$(dirname -- "$script_path")/.."
[[ -f app.py && -f release.py ]] || { echo '找不到第 10 章样例入口' >&2; exit 1; }
[[ "${CONDA_DEFAULT_ENV:-}" == ascend && "${PYTHONNOUSERSITE:-}" == 1 ]] || { echo '请激活 ascend 并设置 PYTHONNOUSERSITE=1' >&2; exit 1; }
[[ "$(realpath -m docs/evidence)" == "$PWD/docs/evidence" ]] || { echo '证据目录不得重定向' >&2; exit 1; }
mkdir -p docs/evidence
{
  date -Is
  uname -a
  if checkout_root=$(git rev-parse --show-toplevel 2>/dev/null) && [[ "$PWD" == "$checkout_root/samples/chapter10" ]]; then
    git rev-parse HEAD
  else
    echo "离线调试目录，无 Git 提交"
  fi
  free -m
  df -h .
  npu-smi info
  head -n 3 /usr/local/Ascend/ascend-toolkit/latest/*-linux/ascend_toolkit_install.info
  python -c 'import sys, sysconfig, site, acl, cv2, numpy; print(sys.executable, sys.version, sysconfig.get_config_var("SOABI"), site.ENABLE_USER_SITE, acl.__file__, cv2.__version__, numpy.__version__)'
  v4l2-ctl --list-devices
} | tee "docs/evidence/system-$(date +%Y%m%d-%H%M%S-%N).txt"
