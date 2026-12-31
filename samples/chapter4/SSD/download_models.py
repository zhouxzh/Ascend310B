#!/usr/bin/env python3
"""Download SSD300 ONNX/OM models from Hugging Face.

The default repository is zhouxzh/SSD300. Model filenames use the
ssd300_{backbone}.{suffix} convention so the 300x300 input size is explicit.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


DEFAULT_REPO = "zhouxzh/SSD300"
DEFAULT_ENDPOINT = os.environ.get("HF_ENDPOINT", "https://hf-mirror.com").rstrip("/")
DEFAULT_BACKBONE = "resnet50"
DEFAULT_BACKBONES = ("resnet18", "resnet34", "resnet50", "resnet101", "resnet152")
SCRIPT_DIR = Path(__file__).resolve().parent
MODEL_DIR = SCRIPT_DIR / "models"
sys.path.insert(0, str(SCRIPT_DIR.parent))
from model_assets import download_model, model_url, resolve_repository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download SSD300 models from Hugging Face.")
    parser.add_argument(
        "--backbone",
        default=DEFAULT_BACKBONE,
        help=(
            "Backbone name, or 'all' for all default backbones "
            f"(default: {DEFAULT_BACKBONE})."
        ),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--onnx", action="store_true", help="Download ONNX model files. This is the default.")
    group.add_argument("--om", action="store_true", help="Download OM model files for Ascend NPU inference.")
    group.add_argument("--all", action="store_true", help="Download both ONNX and OM model files.")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"Hugging Face repo id (default: {DEFAULT_REPO}).")
    parser.add_argument("--revision", default="main", help="Hugging Face branch, tag or commit.")
    parser.add_argument(
        "--endpoint",
        default=DEFAULT_ENDPOINT,
        help=f"Hugging Face endpoint or mirror (default: {DEFAULT_ENDPOINT}).",
    )
    parser.add_argument(
        "--output-dir",
        default=str(MODEL_DIR),
        help="Directory to save downloaded models (default: models/).",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite files that already exist.")
    parser.add_argument("--dry-run", action="store_true", help="Print download URLs without downloading files.")
    return parser.parse_args()


def resolve_backbones(selector: str) -> list[str]:
    if selector == "all":
        return list(DEFAULT_BACKBONES)
    return [selector]


def resolve_suffixes(args: argparse.Namespace) -> list[str]:
    if args.all:
        return ["onnx", "om"]
    if args.om:
        return ["om"]
    return ["onnx"]


def model_filename(backbone: str, suffix: str) -> str:
    return f"ssd300_{backbone}.{suffix}"


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir).expanduser().resolve()
    backbones = resolve_backbones(args.backbone)
    suffixes = resolve_suffixes(args)
    if not args.dry_run:
        try:
            commit, files = resolve_repository(args.endpoint, args.repo, args.revision)
        except (OSError, ValueError, KeyError) as exc:
            print(f"Failed to resolve {args.repo}@{args.revision}: {exc}", file=sys.stderr)
            return 1

    success = 0
    failed = 0

    for backbone in backbones:
        for suffix in suffixes:
            filename = model_filename(backbone, suffix)
            try:
                if args.dry_run:
                    print(f"{filename}: {model_url(args.endpoint, args.repo, args.revision, filename)}")
                else:
                    download_model(args.endpoint, args.repo, commit, files, filename, output_dir / filename,
                                   force=args.force)
                success += 1
            except Exception as exc:
                failed += 1
                print(f"Failed to download {filename}: {exc}")

    total = success + failed
    print(f"Done. success={success}, failed={failed}, total={total}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
