"""按案例、算力下载固定版本，在独立目录中恢复程序需要的相对路径。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.parse import quote
from urllib.request import urlopen

REPO = "zhouxzh/Ascend310B-Models"
REVISION = "b1a498e2af91da8e44aec6e7569d3c5ac743190f"
CASE_REVISIONS = {
    4: "542b706cf294ba922dd27fba56888119d9c5ffe4",
}
TORCHSIG = {
    "8T": ("334c3b381b55", "d8eb4b2ce0f842c96ccc55412cf975d5ee2fc80628c80b3f6663180448a5365a",
           32986572, 2129, 5162),
    "20T": ("89ecde81f3a4", "800b3d3c4ba41d6f03f725acd865950058a1e1239ddaed05068f6962b7456d3d",
            40584513, 3514, 5156),
}
# 固定清单本身的摘要，镜像返回的清单和模型必须同时匹配。
MANIFESTS = {
    1: "4584d0ef660f8ea50c77cd27d0ed180165e01b41827515ffb58a1ea9d5539717",
    2: "31856a6d08242c20067b5bd84636548eaeba4bf78c4e9c9d2458c50054077b28",
    3: "0c33c2bcfe71984e7cbdcf4304fc0cdae00db2254f9bbc177779ab81ad5f122c",
    4: "09fa8af5bfa38e480a0d55b89fa2e8dc4e73c57df69bd05df866c5f17217c8c8",
    5: "efbd294c4e9e6359e84c97c92e8c1e7978a4c5d537ca89d143a10c1239bb9ef8",
    6: "a22f21f02f7c279d46fe92a47a9f02ff5a160cefdce6581bc3aedb8b44e40f0b",
    7: "2550a689fcf10cee7a7f66821a971806796f6a0507384d97ab07308957b911da",
    8: "14ff68d70fe13c17b1a2ec51eda2c34366a31005ba067fc3528d6aa9fdf33f5f",
    9: "36fe0c90068ec4767e8f2c06f05c68d2b388050049e23abd4059e1272d5e4699",
}


def destination(case, row):
    path = Path(row["path"])
    parts = path.parts
    if case in (1, 6):
        return Path(path.name)
    if case == 2:
        return Path(*parts[2:]) if parts[0] == "om" else Path(path.name)
    if case == 3:
        return Path(row["runtime_path"])
    if case == 4:
        # 本仓库转换的 OM 以 ONNX 为来源，下载路径按算力保留。
        if row["source"].startswith("case4/onnx/"):
            return path
        return Path(row["source"].split("/models/", 1)[1])
    if case == 5:
        return Path("generated", path.name)
    if case == 7:
        if parts[0] == "metadata":
            return Path("registry.json")
        if parts[0] == "om":
            return Path("om", path.name)
    if case == 8:
        return Path(path.name)
    return path


def plan(case, tier, manifest, mode="all", profile=None):
    if hashlib.sha256(manifest).hexdigest() != MANIFESTS[case]:
        raise ValueError("模型清单 SHA-256 不匹配")
    selected = {}
    for row in json.loads(manifest)["files"]:
        path = Path(row["path"])
        parts = path.parts
        if len(parts) > 1 and parts[1] in ("8T", "20T") and parts[1] != tier:
            continue
        if mode != "all" and parts[0] in ("onnx", "om") and parts[0] != mode:
            continue
        if case == 9:
            if profile:
                if parts[:2] != ("mindspore", profile):
                    continue
            elif parts[0] == "mindspore" or (tier == "20T" and "tinyllama-1.1b-chat" in parts):
                continue
        target = destination(case, row)
        if target.anchor or ".." in target.parts or target in selected:
            raise ValueError(f"无效路径或重名文件 {target}")
        selected[target] = row
    if not selected or not any(p.suffix in (".om", ".onnx", ".safetensors") for p in selected):
        raise ValueError("没有匹配的模型")
    return selected


def verify(path, row):
    if path.stat().st_size != row["bytes"]:
        raise ValueError(f"文件大小不符 {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != row["sha256"]:
        raise ValueError(f"SHA-256 不符 {path}")


def fetch(base, root, relative, row, check):
    path = root / relative
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"拒绝符号链接 {path}")
    if path.exists() or check:
        verify(path, row)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        tmp = Path(staging) / "payload"
        with urlopen(base + quote(row["path"]), timeout=120) as source, tmp.open("wb") as out:
            shutil.copyfileobj(source, out, 1024 * 1024)
        verify(tmp, row)
        tmp.replace(path)


def piano_metadata(root, files, check):
    """用模型包中的摘要再次核对已经下载的四份验证记录。"""
    bundles = [p for p in files if p.name == "manifest.json"
               and p.parts[:2] == ("piano_ddsp", "bundles")]
    if len(bundles) != 1:
        raise ValueError("每档应有一份 Piano-DDSP 模型包清单")
    path = bundles[0]
    bundle = json.loads((root / path).read_bytes())
    records = set()
    for model in bundle["models"].values():
        record = model["validation"]
        target = path.parent / record["path"]
        if target not in files or files[target]["sha256"] != record["sha256"]:
            raise ValueError(f"验证记录缺失或摘要不符 {target}")
        records.add(target)
    if len(records) != 4:
        raise ValueError("Piano-DDSP 需要四份独立验证记录")

    checksums = root / "manifests" / "SHA256SUMS.txt"
    if checksums.resolve() != checksums or checksums.is_symlink():
        raise ValueError("校验文件路径无效")
    expected = {p.as_posix(): r["sha256"] for p, r in files.items() if p.parts[0] == "om"}
    if not check and not checksums.exists():
        checksums.parent.mkdir(exist_ok=True)
        with checksums.open("x", encoding="utf8", newline="\n") as stream:
            for name, digest in sorted(expected.items()):
                stream.write(f"{digest}  {name}\n")
    actual = {}
    for line in checksums.read_text(encoding="utf8").splitlines():
        digest, name = line.split(maxsplit=1)
        if name in actual:
            raise ValueError(f"重复校验项 {name}")
        actual[name] = digest
    for name, digest in expected.items():
        if name.endswith(".om") and actual.get(name) != digest:
            raise ValueError(f"DDSP-VST 校验清单不匹配 {name}")


def torchsig_bundle(base, root, tier, check):
    """固定清单摘要，保留验证程序要求的同目录相对路径。"""
    folder, digest, om_size, cfg_size, manifest_size = TORCHSIG[tier]
    base += f"experiments/om/{tier}/{folder}/"
    directory = Path("generated", "inference", tier)
    sums = directory / "SHA256SUMS"
    fetch(base, root, sums, {"path": sums.name, "bytes": 487, "sha256": digest}, check)
    prefix = "torchsig_yolo11_b1_mix_headkeep"
    sizes = {
        "torchsig_yolo11_b1.onnx": 38192280,
        prefix + ".om": om_size,
        "yolo11_head_keep_dtype.cfg": cfg_size,
        prefix + ".accepted_v3.manifest.json": manifest_size,
        "repeats.json": 813,
    }
    for line in (root / sums).read_text(encoding="utf8").splitlines():
        sha, name = line.split(maxsplit=1)
        if name not in sizes:
            raise ValueError(f"清单包含未知或重复文件 {name}")
        row = {"path": name, "bytes": sizes.pop(name), "sha256": sha}
        fetch(base, root, directory / name, row, check)
        print("OK", directory / name)
    if sizes:
        raise ValueError("TorchSig 清单缺少文件")
    print(f"案例 5 {tier} TorchSig 已校验 5 个文件")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, choices=MANIFESTS, required=True)
    parser.add_argument("--tier", type=str.upper, choices=["8T", "20T"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", help="案例 5 的 torchsig 扩展或案例 9 的 MindSpore 目录名")
    parser.add_argument("--format", choices=["om", "onnx", "all"], default="all")
    parser.add_argument("--check", action="store_true", help="离线复核已下载文件")
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    args = parser.parse_args(argv)
    rtl = args.case == 5 and args.profile == "torchsig"
    if args.profile and ((not rtl and args.case != 9) or args.format != "all"):
        parser.error("--profile 仅用于案例 5 的 torchsig 或案例 9 的 MindSpore 完整包")
    # 教程中的旧命令也必须写入当前案例的统一目录。独立的旧版导出目录仍可复核。
    case = Path(__file__).resolve().parent / f"case{args.case}"
    if args.output.resolve() == case / "models" and (case / "models/manifest.json").is_file():
        from common.model_downloader import main as install
        options = ["--endpoint", args.endpoint]
        if args.check:
            options.append("--check")
        if args.profile:
            options.extend(["--profile", args.profile])
        if args.format == "onnx":
            return install(case, ["--onnx", *options])
        return install(case, ["--tier", args.tier, *options])
    revision = CASE_REVISIONS.get(args.case, REVISION)
    base = f"{args.endpoint.rstrip('/')}/{REPO}/resolve/{revision}/case{args.case}/"
    root = args.output.resolve()
    index = root / f"case{args.case:02}-{args.tier}.manifest.json"
    other = "20T" if args.tier == "8T" else "8T"
    if (root / f"case{args.case:02}-{other}.manifest.json").exists():
        parser.error("请为 8T 和 20T 使用独立的模型目录")
    if args.case == 5 and (root / "generated" / "inference" / other).exists():
        parser.error("请为 8T 和 20T 使用独立的模型目录")
    if rtl:
        return torchsig_bundle(base, root, args.tier, args.check)
    if index.is_symlink():
        parser.error("清单不能为符号链接")
    if index.exists() or args.check:
        manifest = index.read_bytes()
    else:
        with urlopen(base + "manifest.json", timeout=60) as response:
            manifest = response.read()
    files = plan(args.case, args.tier, manifest, args.format, args.profile)
    if not args.check:
        root.mkdir(parents=True, exist_ok=True)
        if not index.exists():
            with index.open("xb") as out:
                out.write(manifest)
    for target, row in files.items():
        fetch(base, root, target, row, args.check)
        print("OK", target)
    if args.case == 3 and args.format != "onnx":
        piano_metadata(root, files, args.check)
    print(f"案例 {args.case} {args.tier} 已校验 {len(files)} 个文件")


if __name__ == "__main__":
    main()
