#!/bin/bash
# Case 6: ROS 2 smart car - unified Ascend environment
set -euo pipefail

CONDA_SH="${CONDA_SH:-/usr/local/miniconda3/etc/profile.d/conda.sh}"
if [[ ! -r "${CONDA_SH}" ]]; then
    echo "conda activation script not found: ${CONDA_SH}" >&2
    exit 2
fi
# shellcheck disable=SC1090
source "${CONDA_SH}"
if ! conda activate ascend; then
    echo "required conda environment 'ascend' is unavailable" >&2
    exit 2
fi
export PYTHONNOUSERSITE=1

if [[ -r /usr/local/Ascend/ascend-toolkit/set_env.sh ]]; then
    # shellcheck disable=SC1091
    source /usr/local/Ascend/ascend-toolkit/set_env.sh
fi

if [[ "$(python -c 'import platform; print(platform.python_version())')" != "3.9.25" ]]; then
    echo "case6 requires Python 3.9.25 from conda environment 'ascend'" >&2
    exit 2
fi

cd "$(dirname "${BASH_SOURCE[0]}")"
echo "=== Case 6: ROS 2 smart car - unified environment ==="
echo "Installing Python packages into ascend ..."
python -m pip install -r requirements.txt

echo ""
echo "=== setup complete ==="
echo "ROS 2 navigation: python -B ros2/src/ascend_r550_navigation/native_room.py --help"
echo "Optional semantic models: python scripts/download_models.py --list"
