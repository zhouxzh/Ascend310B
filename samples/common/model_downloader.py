"""按当前案例的固定清单安装模型。仅使用 Python 标准库。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .case_assets import detect_tier


def verified(path, row):
    if not path.is_file() or path.stat().st_size != row["bytes"]:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            digest.update(block)
    return digest.hexdigest() == row["sha256"]


def child(root, name):
    if not name or "\\" in name or ":" in name or any(
        part in ("", ".", "..") for part in name.split("/")
    ):
        raise ValueError(f"非法相对路径 {name}")
    path = root / name
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"禁止路径重定向 {path}")
    return path


def fetch(url, path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = child(path.parent, path.name + ".part")
    for attempt in range(3):
        try:
            offset = part.stat().st_size if part.exists() else 0
            if offset >= row["bytes"]:
                if verified(part, row):
                    part.replace(path)
                    return
                raise ValueError(f"请检查未完成文件 {part}")
            request = Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
            with urlopen(request, timeout=90) as stream:
                append = stream.status == 206
                if append and not stream.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                    raise ValueError("续传位置不匹配")
                with part.open("ab" if append else "wb") as out:
                    shutil.copyfileobj(stream, out, 1 << 20)
            if not verified(part, row):
                if part.stat().st_size >= row["bytes"]:
                    part.unlink()
                raise OSError(f"下载校验失败 {path.name}")
            part.replace(path)
            return
        except OSError as exc:
            if isinstance(exc, HTTPError) and exc.code in (403, 429) and url.startswith("https://hf-mirror.com/"):
                url = url.replace("https://hf-mirror.com/", "https://huggingface.co/", 1)
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def select(rows, args, tier):
    for row in rows:
        if tier and row.get("tier", tier) != tier:
            continue
        if args.profile:
            if args.profile == "torchsig":
                if "torchsig" not in row["path"]:
                    continue
            elif not row["path"].startswith("checkpoints/mindspore/" + args.profile + "/"):
                continue
        elif args.onnx:
            if not row["path"].endswith(".onnx") and not row["path"].startswith(("metadata/", "labels/")):
                continue
        elif not args.all and not args.list and row["role"] != "runtime":
            continue
        yield row


def main(case, argv=None, model_catalog=None):
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--tier", type=str.upper, choices=["8T", "20T"])
    scope.add_argument("--onnx", action="store_true", help="仅下载全部 ONNX")
    scope.add_argument("--all", action="store_true", help="含双板、实验版本和权重")
    if model_catalog is not None:
        parser.add_argument("--model", choices=model_catalog, help="按模型名称选择对应产物")
    parser.add_argument("--profile", help="Case5 的 torchsig 或 Case9 的 MindSpore 模型目录名")
    parser.add_argument("--check", action="store_true", help="只做离线校验")
    parser.add_argument("--list", action="store_true", help="列出清单，不下载")
    parser.add_argument("--missing-only", action="store_true", help="只补缺失文件，报告已有损坏文件")
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    args = parser.parse_args(argv)
    case = Path(case).resolve()
    if args.profile and (args.onnx or args.all or case.name not in ("case5", "case9")
                         or (case.name == "case5") != (args.profile == "torchsig")):
        parser.error("--profile 仅适用于 Case5、Case9")
    root = child(case, "models")
    manifest = json.loads(child(root, "manifest.json").read_bytes())
    if manifest["repo"] != "zhouxzh/Ascend310B-Models":
        parser.error("模型仓库错误")
    tier = args.tier
    marker = child(root, ".active-tier")
    selected = getattr(args, "model", None)
    selected_stem = None
    if selected:
        _, selected_stem, size, digest = model_catalog[selected]
        runtime_row = next((row for row in manifest["files"]
                            if row["path"] == f"om/8T/{selected_stem}.om"), None)
        if runtime_row is None or (runtime_row["bytes"], runtime_row["sha256"]) != (size, digest):
            parser.error(f"模型清单与运行目录不一致：{selected}")
        if args.check and not (tier or args.all or args.onnx or args.list or marker.exists()):
            tier = "8T"
    if not (tier or args.all or args.onnx or args.list):
        if args.check and marker.exists():
            tier = marker.read_text(encoding="ascii").strip()
            if tier not in ("8T", "20T"):
                parser.error("算力记录无效")
        elif args.check:
            args.all = True
        else:
            try:
                tier = detect_tier()
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                parser.error(f"{exc}，请指定 --tier 8T、--tier 20T 或 --all")
    rows = list(select(manifest["files"], args, tier))
    if selected_stem is not None:
        rows = [row for row in rows if Path(row["path"]).stem == selected_stem]
    targets = {}
    for row in rows:
        if row.get("warning"):
            print(row["path"], row["warning"])
        path = child(root, row["path"])
        child(root, row["remote"])
        if path in targets or not re.fullmatch("[0-9a-f]{64}", row["sha256"]) or row["bytes"] <= 0:
            parser.error(f"清单异常 {path}")
        targets[path] = row
    if not targets:
        parser.error("没有匹配的模型")
    if args.list:
        for row in rows:
            print(row["path"], row["bytes"], row["role"])
        print(f"{len(rows)} 个文件，共 {sum(r['bytes'] for r in rows):,} 字节")
        return
    missing = []
    errors = []
    for path, row in targets.items():
        if verified(path, row):
            continue
        if args.check or path.exists():
            errors.append(row["path"])
        else:
            missing.append((path, row))
    if errors and not args.missing_only:
        parser.error("文件缺失或校验不符，保留原文件\n" + "\n".join(errors))
    if missing:
        required = sum(row["bytes"] for _, row in missing)
        print(f"需下载 {len(missing)} 个文件，共 {required:,} 字节")
        if required > shutil.disk_usage(root).free:
            parser.error("磁盘可用空间不足")
        base = f"{args.endpoint.rstrip('/')}/{manifest['repo']}/resolve/main/{case.name}/"
        for path, row in missing:
            fetch(base + quote(row["remote"]), path, row)
            print("OK", row["path"])
    if errors:
        parser.error("文件缺失或校验不符，保留原文件\n" + "\n".join(errors))
    if tier and not args.check and not args.profile:
        tmp = child(root, ".active-tier.tmp")
        tmp.write_text(tier + "\n", encoding="ascii")
        tmp.replace(marker)
    print(f"{case.name} {tier or ('ONNX' if args.onnx else '全部')} 已校验 {len(rows)} 个文件")


if __name__ == "__main__":
    raise SystemExit("请进入案例目录，运行 python scripts/download_models.py")
