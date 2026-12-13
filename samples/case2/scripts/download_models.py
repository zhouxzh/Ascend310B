"""下载案例 2 的固定版本模型。"""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from download_case_models import main as download


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", required=True)
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    parser.add_argument("--check", action="store_true")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output-dir", default=str(ROOT / "models"))
    output.add_argument("--script-dir", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    for option in ("all", "om", "onnx"):
        mode.add_argument("--" + option, action="store_const", const=option, dest="mode")
    args = parser.parse_args()
    target = str(ROOT / "scripts") if args.script_dir else args.output_dir
    download(["--case", "2", "--tier", args.tier, "--format", args.mode or "all",
              "--output", target, "--endpoint", args.endpoint] + (["--check"] if args.check else []))


if __name__ == "__main__":
    main()
