"""离线复算单轮 JSONL 或核对完整实验目录。"""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark import summarize


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def verify(path, tier, profile, warmup):
    with path.open(encoding="utf8") as stream:
        header = json.loads(next(stream))
        result = summarize(header, [json.loads(line) for line in stream], warmup)
    if (result["tier"], result["profile"], result["evidence"]) != (tier, profile, "v23"):
        raise ValueError("归档档位、配置或版本不一致")
    log = path.with_suffix(".controls")
    state = json.loads(log.read_text().splitlines()[-1])
    if not state["restored"] or state["requested"] != header["requested"] or state["name"] != header["device"]:
        raise ValueError("控制项记录不一致或恢复失败")
    return dict(result, conditions=header, report_sha256=digest(path))


def checksums(root):
    return "".join(f"{digest(p)}  {p.relative_to(root).as_posix()}\n"
                   for p in sorted(root.rglob("*")) if p.is_file() and p.name != "checksums.sha256")


def audit(root):
    if (root/"checksums.sha256").read_text() != checksums(root):
        raise ValueError("文件集合或摘要不符")
    summary = json.loads((root/"summary.json").read_text())
    if root.parent.parent.name != summary["tier"] or not summary["results"]:
        raise ValueError("归档目录或结果为空")
    for key, item in summary["results"].items():
        if "report_sha256" in item:
            if item != verify(root/(key+".jsonl"), summary["tier"], item["profile"], item["warmup"]):
                raise ValueError(key)
    return summary["status"]


if __name__ == "__main__":
    print("完整性复核完成，原验收结论", audit(Path(sys.argv[1]).resolve()))
