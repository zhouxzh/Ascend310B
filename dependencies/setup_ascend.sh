#!/usr/bin/env bash
# Run on the board from an ordinary user account.
set -eo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="${1:---check}"
case "$mode" in --check|--repair|--create|--system-plan|--system-install) ;; *) echo 'Usage: bash dependencies/setup_ascend.sh [--check|--repair|--create|--system-plan|--system-install]' >&2; exit 2;; esac
[[ "$(uname -m)" == aarch64 ]] || { echo 'Requires an Ascend aarch64 board' >&2; exit 2; }
if [[ "$mode" == --system-plan || "$mode" == --system-install ]]; then
    packages=(v4l-utils alsa-utils pulseaudio-utils libportaudio2 gcc pkg-config libsigrok-dev sigrok-cli libfftw3-single3 rtl-sdr espeak-ng)
    apt-get -s install --no-install-recommends "${packages[@]}"
    if [[ "$mode" == --system-install ]]; then
        # Interactive apt confirmation allows review of package upgrades/removals.
        sudo apt-get install --no-install-recommends "${packages[@]}"
    fi
    exit 0
fi
source /usr/local/miniconda3/etc/profile.d/conda.sh
if [[ "$mode" == --create ]]; then
    if conda env list | awk '$1=="ascend" {found=1} END {exit !found}'; then
        echo 'ascend already exists; use --check or --repair' >&2; exit 2
    fi
    conda create -y -n ascend python=3.9.25 pip
fi
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
if [[ "$mode" == --create ]]; then
    python -m pip install --only-binary=:all: -r "$here/requirements-ascend.txt" \
        -c "$here/ascend-py39-cann80-20261220.constraints.txt"
    python -m pip install --no-deps "$here/../samples/case9"
    mode=--check
fi
if [[ "$mode" == --repair ]]; then
    if ! python -m pip show ascend-edge-chat >/dev/null 2>&1; then
        python -m pip install --no-deps "$here/../samples/case9"
    fi
    python "$here/check_ascend_environment.py" --repair
else
    python "$here/check_ascend_environment.py"
fi
