"""Case5 运行和转换共用的模型目录。"""
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CASE.parent))
from common.case_assets import detect_tier, om_dir

SOC = {"8T": "Ascend310B4", "20T": "Ascend310B1"}
IQ_STEM = "rtl_iq_dft_2048ksps_b16_n1024"


def runtime_dir() -> Path:
    return om_dir(CASE)


def torchsig_dir() -> Path:
    return runtime_dir() / "torchsig"


def volk_dirs(custom=None, *, target=None):
    """显式指定目录时兼容既有的 ONNX、OM 同目录实验。"""
    if custom is not None:
        return custom, custom
    return CASE / "models" / "onnx" / "volk", (target or runtime_dir()) / "volk"


def conversion_target(soc_version=None, output=None):
    """只在板端转换前识别芯片，避免误写其他算力的目录。"""
    tier = detect_tier()
    expected = SOC[tier]
    if soc_version is not None and soc_version != expected:
        raise ValueError(f"{tier} requires --soc-version {expected}")
    target = CASE / "models" / "om" / tier
    selected = runtime_dir()
    if selected != target and (selected.name in SOC or any(
        (target.parent / name).is_dir() for name in SOC
    )):
        raise ValueError(f"Run python scripts/download_models.py --tier {tier} first")
    if output is not None:
        destination = Path(output).resolve()
        for other in SOC:
            if other != tier and destination.is_relative_to((target.parent / other).resolve()):
                raise ValueError(f"{tier} cannot write into the {other} model directory")
    return expected, target
