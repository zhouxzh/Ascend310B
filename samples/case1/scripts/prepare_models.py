"""下载教材人脸模型，或在指定的目标板上重新转换。"""
import argparse
from pathlib import Path
import subprocess
import sys

CASE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE_ROOT.parent))
from download_case_models import main as download


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", type=str.upper, choices=("8T", "20T"), required=True)
    parser.add_argument("--output", type=Path, default=CASE_ROOT / "models")
    parser.add_argument("--force", action="store_true", help="允许 ATC 重建已有 OM")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download-only", action="store_true", help="只取 ONNX")
    mode.add_argument("--convert-only", action="store_true", help="使用已校验的 ONNX 离线转换")
    mode.add_argument("--native", action="store_true", help="直接下载对应算力的 ONNX 和 OM")
    args = parser.parse_args()
    request = ["--case", "1", "--tier", args.tier, "--output", str(args.output)]
    if not args.native:
        request.extend(["--format", "onnx"])
    if args.convert_only:
        request.append("--check")
    download(request)
    if args.native or args.download_only:
        return

    soc = {"8T": "Ascend310B4", "20T": "Ascend310B1"}[args.tier]
    for name, output, size in (("det_500m", "face_detection", 640),
                               ("w600k_mbf", "face_recognition", 112)):
        dest = args.output / output
        if dest.with_suffix(".om").exists() and not args.force:
            raise FileExistsError(f"目标 OM 已存在，请换用独立目录 {dest}.om")
        subprocess.run(["atc", f"--model={args.output / name}.onnx", "--framework=5",
                        f"--output={dest}", f"--soc_version={soc}",
                        f"--input_shape=input.1:1,3,{size},{size}"], check=True)


if __name__ == "__main__":
    main()
