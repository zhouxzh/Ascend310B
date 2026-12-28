"""复用案例 2 的 SSD 模型，不改写活动档位。"""
import argparse
import json
import os
from pathlib import Path
import sys

SAMPLES = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SAMPLES))
from common.model_downloader import child, detect_tier, fetch, verified

# 版本目录携带自身的代码与清单，模型和数据仍由同一仓库的案例 2 管理。
HOST = next(p for p in (SAMPLES, *SAMPLES.parents) if p.name == "samples")
MODELS = HOST / "case2/models"
MODELS_BY_PROFILE = {"baseline": "ssd300_resnet50", "r18": "ssd300_resnet18",
                     "optimized": "ssd300_resnet18",
                     "lut": "ssd300_resnet18",
                     "fast": "ssd320_mobilenetv3_small_050", "v2": "ssd320_mobilenetv2_050"}


def artifact(tier, profile="baseline", base=SAMPLES):
    name = MODELS_BY_PROFILE[profile]
    rel = f"om/{tier}/{name}.om" if tier else f"onnx/{name}.onnx"
    manifest = json.loads(child(base / "case2/models", "manifest.json").read_bytes())
    if (manifest["repo"], manifest["revision"]) != ("zhouxzh/Ascend310B-Models", "main"):
        raise ValueError("模型源与教材约定不符")
    row, = [item for item in manifest["files"] if item["path"] == rel]
    if row["remote"] != rel or row.get("tier") != tier:
        raise ValueError(rel)
    return child(MODELS, rel), row


def checked(tier, profile="baseline", base=SAMPLES):
    path, row = artifact(tier, profile, base)
    if not verified(path, row):
        raise ValueError(f"模型缺失或摘要不符 {path}")
    return path, row["sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--tier", choices=["8T", "20T"])
    scope.add_argument("--all", action="store_true")
    scope.add_argument("--onnx", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--missing-only", action="store_true")
    args = parser.parse_args()
    if args.all or (args.list and not args.tier and not args.onnx):
        tiers = ["8T", "20T", None]
    elif args.onnx:
        tiers = [None]
    else:
        tiers = [args.tier or detect_tier()]
    errors = []
    profiles = [args.profile] if args.profile else (list(MODELS_BY_PROFILE) if args.all or args.list else ["baseline"])
    seen = set()
    for tier, profile in ((t, p) for t in tiers for p in profiles):
        path, row = artifact(tier, profile)
        if path in seen:
            continue
        seen.add(path)
        print(row["path"], row["bytes"], row["sha256"])
        if args.list or verified(path, row):
            continue
        if args.check or path.exists():
            errors.append(row["path"])
            if not args.missing_only and not args.check:
                break
            continue
        endpoint = os.getenv("HF_ENDPOINT", "https://hf-mirror.com").rstrip("/")
        fetch(f"{endpoint}/zhouxzh/Ascend310B-Models/resolve/main/case2/{row['remote']}", path, row)
        checked(tier, profile)
    if errors:
        parser.error("缺失或校验失败，保留已有文件 " + ", ".join(errors))


if __name__ == "__main__":
    main()
