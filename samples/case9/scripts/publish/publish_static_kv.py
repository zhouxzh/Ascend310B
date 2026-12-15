"""按教材下载锁核验并发布 8T 或 20T 的静态 KV 文件。"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))
from publish_case_models import REPO, SOC, PublishError, check_local, hub_api, publish

LOCKS = {"8T": "release-8t-static-kv.lock.json", "20T": "20t-acl-b1-download.lock.json"}
MODEL = "qwen2.5-0.5b-instruct-static-kv-1024"
PREFIX = "case9/"


def inventory(tier, input_dir):
    config = ROOT / "configs"
    lock = json.loads((config / LOCKS[tier]).read_text(encoding="utf-8"))
    if (lock["source"]["repository"] != REPO or lock["target"]["tier"] != tier
            or lock["target"]["soc"] != SOC[tier]):
        raise PublishError("下载锁与仓库或算力不匹配")
    chip, suffix = ("b4", "v2") if tier == "8T" else ("b1", "b1")
    paths = {
        "onnx": f"onnx/{MODEL}/qwen25-static-kv-1024-v2.onnx",
        "tokenizer": f"tokenizers/{MODEL}/tokenizer.json",
        "tokenizer-config": f"tokenizers/{MODEL}/tokenizer_config.json",
        "license": "licenses/licenses/qwen/LICENSE",
        chip + "-om": f"om/{tier}/{MODEL}/qwen25-static-kv-1024-{suffix}.om",
    }
    local_only = {"controller-contract", "tokenizer-lock", chip + "-descriptor-contract",
                  chip + "-om-upstream-lock"}
    rows = []
    for item in lock["artifacts"]:
        name = item["name"]
        remote = item["source_path"]
        if name in local_only:
            if remote != "contracts/" + Path(remote).name:
                raise PublishError("本地附件路径无效")
            check_local(config / remote, item)
            local_only.remove(name)
            continue
        relative = paths.pop(name, None)
        if not relative or remote != PREFIX + relative:
            raise PublishError(f"不允许的上传目标 {remote}")
        if input_dir is None:
            original = ROOT / "models"
            if name == "license":
                local = original / "licenses/licenses/qwen/LICENSE"
            elif name.endswith("-om"):
                local = original / "om" / tier / "qwen25-kv1024" / Path(relative).name
            elif name == "onnx":
                local = original / "onnx" / "qwen25-kv1024" / Path(relative).name
            else:
                local = original / "tokenizer" / "qwen25-kv1024" / Path(relative).name
        else:
            local = input_dir.resolve() / relative
        check_local(local, item)
        rows.append(dict(item, local=local, hub_path=remote))
    if paths or local_only:
        raise PublishError("缺少静态 KV 文件或本地附件")
    return rows


def main(argv=None, default_tier=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=LOCKS, type=str.upper, default=default_tier,
                        required=default_tier is None)
    parser.add_argument("--input-dir", type=Path, help="按 case9/ 目录结构存放的文件根目录")
    parser.add_argument("--endpoint", default="https://huggingface.co")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true", help="实际提交，默认仅核查")
    args = parser.parse_args(argv)
    rows = inventory(args.tier, args.input_dir)
    print(REPO, args.tier)
    for row in rows:
        print(row["hub_path"], row["bytes"], row["sha256"])
    if args.apply:
        revision = publish(hub_api(args.endpoint), rows, f"Publish {args.tier} Qwen static KV assets")
        print(f"{REPO}@{revision}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
