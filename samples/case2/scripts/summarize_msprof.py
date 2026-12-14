"""以 msprof 的模型迭代结束时间划分算子，去除预热并汇总无采集基线。"""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path

import numpy as np


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def summarize(folder):
    base, prof = [json.loads((folder / name).read_bytes()) for name in ("base.json", "profile.json")]
    for key in ("model", "sha256", "image", "tensor", "warmup", "repeats"):
        if base[key] != prof[key]:
            raise ValueError(f"{folder} 两轮的 {key} 不一致")
    if base["profile"] or not prof["profile"] or len(base["host_ms"]) != 300 or len(prof["host_ms"]) != 30:
        raise ValueError("基线和采集的运行次数不符")
    path, = folder.glob("PROF_*/mindstudio_profiler_output")
    steps, = path.glob("step_trace_*.csv")
    ops, = path.glob("op_summary_*.csv")
    records = list(rows(steps))
    warm = prof["warmup"]
    if len(records) != warm + 30 or len({r["Model ID"] for r in records}) != 1:
        raise ValueError(f"{folder} 迭代数或模型数异常")
    ends = [Decimal(r["Iteration End(us)"].strip()) for r in records]
    if any(a >= b for a, b in zip(ends, ends[1:])):
        raise ValueError("模型迭代时间顺序异常")
    elapsed = np.array([float(r["Iteration Time(us)"]) / 1000 for r in records[warm:]])
    if not np.isfinite(elapsed).all() or np.min(elapsed) <= 0:
        raise ValueError("设备时间异常")
    counts = Counter()
    durations = Counter()
    for op in rows(ops):
        step = bisect_left(ends, Decimal(op["Task Start Time(us)"].strip()))
        counts[step] += 1
        if step >= warm:
            durations[op["OP Type"]] += float(op["Task Duration(us)"])
    if set(counts) != set(range(len(records))) or len(set(counts.values())) != 1:
        raise ValueError(f"{folder} 算子数不一致 {counts}")
    return dict(model=base["model"], sha256=base["sha256"], image=base["image"], tensor=base["tensor"],
                host_ms=base["mean_ms"], host_p50=base["p50_ms"], host_p95=base["p95_ms"],
                fps=1000 / base["mean_ms"], profiled_host_ms=prof["mean_ms"],
                device_ms=float(elapsed.mean()), device_p50=float(np.median(elapsed)),
                device_p95=float(np.percentile(elapsed, 95)), ops_per_step=counts[0],
                op_us=dict(durations), iterations_ms=elapsed.tolist(), run=path.parent.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    result = [summarize(f.parents[2]) for f in sorted(args.folder.glob("*/PROF_*/mindstudio_profiler_output/step_trace_*.csv"))]
    print(json.dumps(result, allow_nan=False))
