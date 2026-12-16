#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_root="$(cd -- "$script_dir/.." && pwd)"
cd "$project_root"

source /usr/local/Ascend/ascend-toolkit/set_env.sh
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source scripts/native_env.sh

export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1

for arg in "$@"; do
    case "$arg" in
        --models-dir|--models-dir=*|-h|--help)
            exec python -m time_frequency_dashboard.benchmark_volk_npu "$@"
            ;;
    esac
done

manifest="$(python - <<'PY'
from time_frequency_dashboard.model.paths import conversion_target, volk_dirs
_, target = conversion_target()
print(volk_dirs(target=target)[1] / "manifest.json")
PY
)"
if [[ ! -f "$manifest" ]]; then
    python -m time_frequency_dashboard.model.prepare_volk_benchmarks
fi
exec python -m time_frequency_dashboard.benchmark_volk_npu "$@"
