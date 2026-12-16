"""Case5 运行和转换共用的模型目录。"""
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASE.parent))
from common.case_assets import detect_tier, om_dir

SOC = {"8T": "Ascend310B4", "20T": "Ascend310B1"}
IQ_STEM = "rtl_iq_dft_2048ksps_b16_n1024"


def runtime_dir():
    return om_dir(CASE)


def iq_target(soc_version=None):
    tier = detect_tier()
    expected = SOC[tier]
    if soc_version is not None and soc_version != expected:
        raise ValueError(f"{tier} requires --soc-version {expected}")
    target = CASE / "models" / "om" / tier
    if runtime_dir() != target:
        raise ValueError(f"Run python scripts/download_models.py --tier {tier} first")
    return expected, target
