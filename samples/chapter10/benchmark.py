"""离线读取一次有限帧采样，排除预热后重新计算分位数。"""
import argparse
import json
from math import ceil
from pathlib import Path


def summarize(header, rows, warmup):
    if len(rows) != header["frames"] or not 0 <= warmup <= len(rows) - 2:
        raise ValueError("记录不完整或预热后不足两帧")
    last = None
    for i, row in enumerate(rows, 1):
        if (row["tier"] != header["tier"] or row["model_sha256"] != header["model_sha256"]
                or row["processed"] != i or row["captured"] != i + row["dropped"]
                or not row["read_ms"] <= row["taken_ms"] <= row["encoded_ms"] <= row["published_ms"]
                or (last and (row["read_ms"] <= last["read_ms"]
                              or row["encoded_ms"] <= last["encoded_ms"]
                              or row["dropped"] < last["dropped"]))):
            raise ValueError(f"第 {i} 帧与记录约定不符")
        last = row
    before = rows[warmup - 1] if warmup else {"captured": 0, "dropped": 0}
    measured = rows[warmup:]
    n = len(measured)
    elapsed = measured[-1]["encoded_ms"] - measured[0]["encoded_ms"]
    acquired = measured[-1]["captured"] - before["captured"]
    dropped = measured[-1]["dropped"] - before["dropped"]

    def p95(values):
        return round(sorted(values)[ceil(.95*n)-1], 3)

    def span(end, start="read_ms"):
        return p95(row[end] - row[start] for row in measured)

    capture_ms = measured[-1]["read_ms"] - measured[0]["read_ms"]
    capture_fps = 1000*(measured[-1]["captured"] - measured[0]["captured"])/capture_ms
    return {"tier": header["tier"], "model_sha256": header["model_sha256"],
            "profile": header.get("profile", "baseline"), "capture_fps": round(capture_fps, 3),
            "warmup": warmup, "processed": n, "captured": acquired, "dropped": dropped,
            "drop_fraction": dropped / acquired, "fps": round(1000*(n-1)/elapsed, 3),
            "p95_ms": {"queue": span("taken_ms"), "read_to_encode": span("encoded_ms"),
                       "read_to_publish": span("published_ms"),
                       **{stage: p95(row["stages_ms"][stage] for row in measured)
                          for stage in ("preprocess", "inference", "decode")}},
            "alarms": sum(row["alarm"] for row in measured)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--warmup", type=int, default=50)
    args = parser.parse_args()
    with args.report.open(encoding="utf-8") as stream:
        result = summarize(json.loads(next(stream)), [json.loads(line) for line in stream], args.warmup)
    print(json.dumps(result, indent=2))
