"""案例资源定位。只在下载入口探测设备，导入模块不会联网或调用 NPU。"""
import os
from pathlib import Path
import re
import subprocess


def detect_tier():
    text = subprocess.check_output(["npu-smi", "info"], text=True, timeout=15)
    chips = set(re.findall(r"\b(?:Ascend)?310B(\d+)\b", text, re.I))
    if chips == {"4"}:
        return "8T"
    if chips == {"1"}:
        return "20T"
    raise ValueError("无法唯一确定板端算力，请指定 --tier 8T 或 --tier 20T")


def om_dir(root):
    """显式配置优先，其次使用下载时选择的算力。兼容旧的单目录安装。"""
    models = Path(root) / "models"
    tier = os.getenv("ASCEND_MODEL_TIER", "").upper()
    marker = models / ".active-tier"
    if not tier and marker.is_file():
        tier = marker.read_text(encoding="ascii").strip()
    if tier:
        if tier not in ("8T", "20T"):
            raise ValueError("ASCEND_MODEL_TIER 只能为 8T 或 20T")
        return models / "om" / tier
    present = [models / "om" / t for t in ("8T", "20T") if (models / "om" / t).is_dir()]
    if len(present) == 1:
        return present[0]
    if not present and not (models / "manifest.json").exists():
        return models / "om" if (models / "om").is_dir() else models
    # 开发电脑可同时保存两套模型，未经选择不得隐式用其中一套。
    return models / "om"


def run_dataset(case, argv=None):
    """案例入口固定数据目录，只把子集、镜像和校验选项交给使用者。"""
    from download_case_datasets import main
    main(argv, case_dir=Path(case).resolve())


SOC_BY_TIER = {"8T": "Ascend310B4", "20T": "Ascend310B1"}


def native_target(root, soc=None, output=None, *, dry_run=False):
    """真实转换以本板芯片为准。离线预演只使用显式目标或已选择的算力。"""
    selected = om_dir(root).name
    if dry_run:
        tier = next((t for t, chip in SOC_BY_TIER.items() if chip == soc), selected)
        if tier not in SOC_BY_TIER:
            raise ValueError("离线预演请指定 --soc-version")
    else:
        tier = detect_tier()
    expected = SOC_BY_TIER[tier]
    if soc and soc != expected:
        raise ValueError(f"{tier} 需要 --soc-version {expected}，收到 {soc}")
    if not dry_run and selected in SOC_BY_TIER and selected != tier:
        raise ValueError(f"当前选择 {selected}，本板为 {tier}，请检查 ASCEND_MODEL_TIER 和 models/.active-tier")
    base = Path(root) / "models" / "om"
    destination = Path(output).resolve() if output else (base / tier).resolve()
    for other in SOC_BY_TIER:
        if other != tier and destination.is_relative_to((base / other).resolve()):
            raise ValueError(f"{tier} 不能写入 {other} 目录")
    return tier, expected


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="供板端转换脚本核对算力和输出目录")
    parser.add_argument("case", type=Path)
    parser.add_argument("--soc-version")
    parser.add_argument("--output")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        print(*native_target(args.case, args.soc_version, args.output, dry_run=args.dry_run))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
