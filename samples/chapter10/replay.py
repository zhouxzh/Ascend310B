"""读取合成框序列，检查告警时刻。无图像、无模型。"""
import argparse
import hashlib
import json
from itertools import zip_longest
from pathlib import Path

from rules import ROOT, DEFAULT, Alarm, config, people

FIXTURE = ROOT / "fixtures/door.json"


def first_change(expected, observed):
    for want, got in zip_longest(expected, observed):
        if want is None or got is None:
            return dict(ms=(want or got)[0], field="frame", expected=want, actual=got)
        if len(want) != 4:
            raise ValueError("预期观测应含时间、人数、状态和事件")
        for field, a, b in zip(("time", "people", "state", "event"), want, got):
            if a != b:
                return dict(ms=min(want[0], got[0]), field=field, expected=a, actual=b)
    return None


def run(data, cfg):
    alarm = Alarm(cfg)
    trace, events, observed = [], [], []
    for stamp, keys in data["frames"]:
        boxes = [data["boxes"][key] for key in keys]
        n = len(list(people(boxes, *data["size"], cfg)))
        event = alarm.observe(stamp, n)
        observed.append([stamp, n, alarm.state, event])
        if event:
            events.append(event["confirmed_ms"])
        trace.append([stamp, n, alarm.state, bool(event)])
    if not data.get("expected"):
        raise ValueError("缺少逐帧预期 expected")
    change = first_change(data["expected"], observed)
    return {"kind": "synthetic", "config": cfg, "trace": trace, "events_ms": events,
            "events": [row[3] for row in observed if row[3] is not None],
            "first_change": change, "passed": change is None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=FIXTURE)
    parser.add_argument("--config", type=Path, default=DEFAULT)
    parser.add_argument("--hold-ms", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    cfg = config(args.config)
    if args.hold_ms is not None:
        if args.hold_ms <= 0:
            parser.error("确认时间必须为正")
        cfg["hold_ms"] = args.hold_ms
    raw = args.input.read_bytes()
    result = run(json.loads(raw), cfg)
    result["fixture_sha256"] = hashlib.sha256(raw).hexdigest()
    if args.baseline:
        base = json.loads(args.baseline.read_bytes())
        if base["fixture_sha256"] != result["fixture_sha256"] or not base["passed"]:
            parser.error("基线未通过或输入不同")
        result["diff"] = {"before_ms": base["events_ms"], "after_ms": result["events_ms"],
                          "changed": [k for k in cfg if cfg[k] != base["config"].get(k)]}
    report = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            print(report, file=stream)
    for stamp, n, state, fired in result["trace"]:
        print(f"{stamp:5} {n} {state:8} {'ALARM' if fired else ''}")
    print(result.get("diff", result["events_ms"]))
    if result["first_change"]:
        print(result["first_change"])
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
