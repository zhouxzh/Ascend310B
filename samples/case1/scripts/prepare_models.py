"""下载教材人脸模型，或在指定的目标板上重新转换。"""
import argparse
import os
from uuid import uuid4
from pathlib import Path
import subprocess
import sys
import tempfile

CASE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE_ROOT.parent))
from common.model_downloader import main as download
from common.case_assets import SOC_BY_TIER, native_target


def install_pair(work, target, names):
    # 同目录硬链接留存旧版。恢复失败时保留备份，避免临时目录清理掉唯一副本。
    backups = {}
    installed = []
    try:
        for name in names:
            dest = target / name
            if dest.is_symlink():
                raise ValueError(f"不能替换符号链接 {dest}")
            if dest.exists():
                backup = target / f".{name}.{uuid4().hex}.bak"
                os.link(dest, backup)
                backups[dest] = backup
        for name in names:
            dest = target / name
            (work / name).replace(dest)
            installed.append(dest)
    except BaseException:
        for dest in reversed(installed):
            if dest in backups:
                backups.pop(dest).replace(dest)
            else:
                dest.unlink(missing_ok=True)
        raise
    finally:
        for path in backups.values():
            path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", type=str.upper, choices=("8T", "20T"), required=True)
    parser.add_argument("--force", action="store_true", help="允许 ATC 重建已有 OM")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download-only", action="store_true", help="只取 ONNX")
    mode.add_argument("--convert-only", action="store_true", help="使用已校验的 ONNX 离线转换")
    mode.add_argument("--native", action="store_true", help="直接下载对应算力的 ONNX 和 OM")
    args = parser.parse_args()
    if not (args.native or args.download_only):
        _, soc = native_target(CASE_ROOT, SOC_BY_TIER[args.tier])
    request = ["--onnx"]
    if args.convert_only:
        request.append("--check")
    download(CASE_ROOT, request)
    if args.native:
        download(CASE_ROOT, ["--tier", args.tier])
    if args.native or args.download_only:
        return

    target = CASE_ROOT / "models" / "om" / args.tier
    target.mkdir(parents=True, exist_ok=True)
    models = (("det_500m", "face_detection", 640), ("w600k_mbf", "face_recognition", 112))
    for _, output, _ in models:
        if (target / f"{output}.om").exists() and not args.force:
            raise FileExistsError(f"目标 OM 已存在 {output}.om")
    # 两个模型都成功后才更新运行目录，避免第二次转换出错时留下半套结果。
    with tempfile.TemporaryDirectory(dir=target) as work:
        for name, output, size in models:
            prefix = Path(work) / output
            subprocess.run(["atc", f"--model={CASE_ROOT / 'models' / 'onnx' / name}.onnx", "--framework=5",
                            f"--output={prefix}", f"--soc_version={soc}",
                            f"--input_shape=input.1:1,3,{size},{size}"], check=True)
            om = prefix.with_suffix(".om")
            if not om.is_file() or not om.stat().st_size:
                raise RuntimeError(f"ATC 未生成 {om.name}")
        install_pair(Path(work), target, [f"{output}.om" for _, output, _ in models])


if __name__ == "__main__":
    main()
