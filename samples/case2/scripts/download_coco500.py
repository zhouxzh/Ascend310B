"""兼容入口，从教材数据集仓库获取 COCO 500 抽样索引并校验图片。"""
import argparse
import hashlib
import os
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE.parent))
from download_case_datasets import FILES, gallery, main as download


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=CASE / "data/coco500")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check and not (args.output / "coco500.json").exists():
        # 已有旧版离线目录可能仅保留图片和标注，索引随源码提供。
        index = Path(__file__).with_name("coco500.json").read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(index).hexdigest() != FILES["coco500"][2]:
            raise ValueError("COCO500 抽样索引校验失败")
        gallery(args.output, index, True, os.getenv("HF_ENDPOINT", "https://hf-mirror.com"), "coco500")
        return
    command = ["--case", "2", "--subset", "coco500", "--output", str(args.output)]
    if args.check:
        command.append("--check")
    download(command)


if __name__ == "__main__":
    main()
