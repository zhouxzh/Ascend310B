"""为第10章生成可复测的版本快照，模型和持久数据留在原位置。"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from rules import ROOT, DEFAULT, config
from scripts.download_models import MODELS_BY_PROFILE, artifact, checked, MODELS, child, verified

SHARED = ("common/model_downloader.py", "common/case_assets.py",
          "case2/models/manifest.json", "case2/utils/opencv_runtime.py",
          "case2/ssdlite/backend_base.py", "case2/ssdlite/decoder.py",
          "case2/ssdlite/npu_backend.py")
RUNTIME = ("app.py", "rules.py", "monitor.py", "pipeline.py", "index.html",
           "configs/default.json", "requirements.txt", "scripts/__init__.py",
           "scripts/download_models.py", "scripts/check_video.py", "person_decoder.py")
TOOLS = ("release.py", "replay.py", "fixtures/door.json", "benchmark.py",
         "scripts/collect_system_status.sh", "scripts/measure_capture.py",
         "tests/test_lab.py", "tests/test_release.py", "tests/test_decoder.py", "operate.py",
         "scripts/check_events.py")


LEGACY = SHARED + tuple("chapter10/" + x for x in RUNTIME + TOOLS)
RUNTIME += ("scripts/camera_controls.py",)
TOOLS += ("scripts/run_acceptance.py", "scripts/verify_evidence.py", "tests/test_acceptance.py")


def paths():
    return SHARED + tuple("chapter10/" + x for x in RUNTIME + TOOLS)


def release_dir(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", name):
        raise ValueError("无效版本名")
    dest = ROOT / "outputs/releases" / name
    if dest.resolve() != dest:
        raise ValueError("拒绝重定向版本路径")
    return dest


def content(base, name, cfg, normalize):
    path = cfg if name == "chapter10/configs/default.json" else base / name
    if path.is_symlink() or path.resolve() != path.absolute():
        raise ValueError(f"拒绝重定向文件 {path}")
    raw = path.read_bytes()
    return raw.replace(b"\r\n", b"\n") if normalize else raw


def inventory(tier, profile="baseline", cfg=DEFAULT, base=ROOT.parent, exact=False):
    config(cfg)
    files = {name: hashlib.sha256(content(base, name, cfg, not exact)).hexdigest()
             for name in paths()}
    return dict(tier=tier, profile=profile, model=artifact(tier, profile, base)[1],
                files=files, mode="bytes" if exact else "source-lf",
                validation_tools=list(TOOLS))


def compare(old, current):
    for key in ("tier", "profile", "model", "mode", "validation_tools"):
        if old.get(key) != current[key]:
            raise ValueError(f"清单字段不一致 {key}")
    a, b = old["files"], current["files"]
    diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    if diff:
        raise ValueError("文件摘要不匹配 " + str(diff))


def stage(name, tier, profile, cfg):
    dest = release_dir(name)
    source = inventory(tier, profile, cfg)
    dest.mkdir(parents=True, exist_ok=False)
    for rel in paths():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content(ROOT.parent, rel, cfg, True))
    published = inventory(tier, profile, dest / "chapter10/configs/default.json", dest, True)
    compare(dict(source, mode="bytes"), published)
    published.update(build=name, schema=2, profiles=dict(MODELS_BY_PROFILE),
                     config_sha256=hashlib.sha256(json.dumps(config(cfg), sort_keys=True).encode()).hexdigest())
    try:
        published["source_commit"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
        published["modified"] = bool(subprocess.check_output(
            ["git", "status", "--porcelain", "--", ".", *("../"+f for f in SHARED)], cwd=ROOT))
    except (FileNotFoundError, subprocess.CalledProcessError):
        published.update(source_commit=None, modified=True)
    (dest / "inventory.json").write_text(json.dumps(published, indent=2), encoding="utf-8")
    return dest


def verify(name, require_model=False):
    dest = release_dir(name)
    snapshot = json.loads((dest / "inventory.json").read_bytes())
    if snapshot["build"] != name:
        raise ValueError("版本标识不符")
    tier, profile = snapshot["tier"], snapshot["profile"]
    files = snapshot["files"]
    if (snapshot.get("schema", 1) not in (1, 2) or snapshot["mode"] != "bytes"
            or tier not in ("8T", "20T") or not set(LEGACY) <= files.keys()):
        raise ValueError("快照格式或必要文件不完整")
    for rel, digest in files.items():
        path = dest / rel
        if (not path.resolve().is_relative_to(dest) or path.is_symlink()
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError(f"文件摘要不匹配 {rel}")
    actual = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    if actual != set(files) | {"inventory.json"}:
        raise ValueError("快照含未登记文件")
    module = ast.parse((dest / "chapter10/scripts/download_models.py").read_bytes())
    mapping, = [ast.literal_eval(n.value) for n in module.body if isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == "MODELS_BY_PROFILE" for t in n.targets)]
    if snapshot.get("schema") == 2:
        cfg = config(dest / "chapter10/configs/default.json")
        if (snapshot["profiles"] != mapping or snapshot["config_sha256"] !=
                hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()):
            raise ValueError("快照映射或配置不匹配")
    rel = f"om/{tier}/{mapping[profile]}.om"
    manifest = json.loads((dest / "case2/models/manifest.json").read_bytes())
    model, = [r for r in manifest["files"] if r["path"] == rel and r["tier"] == tier]
    if model != snapshot["model"] or (require_model and not verified(child(MODELS, rel), model)):
        raise ValueError("快照模型不匹配")
    subprocess.run([sys.executable, "-B", "replay.py"], cwd=dest / "chapter10",
                   check=True, stdout=subprocess.DEVNULL)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", required=True, choices=["8T", "20T"])
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE, default="baseline")
    parser.add_argument("--config", type=Path, default=DEFAULT)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--create", type=Path)
    group.add_argument("--check", type=Path)
    group.add_argument("--stage")
    parser.add_argument("--require-model", action="store_true")
    args = parser.parse_args()
    if args.require_model:
        checked(args.tier, args.profile)
    if args.stage:
        dest = stage(args.stage, args.tier, args.profile, args.config)
        verify(args.stage)
        print(dest)
    else:
        current = inventory(args.tier, args.profile, args.config)
        if args.create:
            args.create.parent.mkdir(parents=True, exist_ok=True)
            with args.create.open("x", encoding="utf-8") as out:
                json.dump(current, out, indent=2)
        else:
            compare(json.loads(args.check.read_bytes()), current)
    print(args.tier, "已核对模型实物" if args.require_model else "仅代码和模型元数据")


if __name__ == "__main__":
    main()
