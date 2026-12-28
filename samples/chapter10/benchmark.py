"""离线读取一次有限帧采样，排除预热后重新计算分位数。"""
import argparse
import json
import hashlib
from scripts.download_models import artifact, MODELS_BY_PROFILE
from math import ceil, isfinite
from pathlib import Path


def summarize(header, rows, warmup):
    tier, profile = header["tier"], header.get("profile", "baseline")
    if tier not in ("8T", "20T") or profile not in MODELS_BY_PROFILE:
        raise ValueError("未知档位或配置")
    path, model = artifact(tier, profile)
    if (header["model_sha256"] != model["sha256"] or header.get("model", path.stem) != path.stem
            or header.get("inject_miss") or header.get("demo")):
        raise ValueError("模型不符或混入演练")
    strict = header.get("schema") == 2
    if header.get("schema", 1) not in (1, 2) or (header.get("version") == "2.3" and not strict):
        raise ValueError("未知报告格式")
    fields = ("profile", "version", "model", "fixed_cadence", "demo", "inject_miss")
    if strict:
        fields += ("schema", "run_id", "controls", "requested", "build", "camera", "device",
                   "fourcc", "width", "height", "nominal_fps", "config_sha256")
        if (any(header.get(k) is None for k in fields)
                or min(header["width"], header["height"]) <= 0
                or not header["requested"].items() <= header["controls"].items()
                or hashlib.sha256(json.dumps(header["config"], sort_keys=True).encode()).hexdigest()
                != header["config_sha256"]):
            raise ValueError("实验条件缺失或不一致")
    if type(header["frames"]) is not int or type(warmup) is not int:
        raise ValueError("帧数与预热数应为整数")
    if len(rows) != header["frames"] or not 0 <= warmup <= len(rows) - 2:
        raise ValueError("记录不完整或预热后不足两帧")
    last = None
    for i, row in enumerate(rows, 1):
        if last and any(last.get(k) != row.get(k) for k in ("width", "height", "nominal_fps")):
            raise ValueError("视频模式发生变化")
        if any((k in header) != (k in row) or header.get(k) != row.get(k) for k in fields):
            raise ValueError(f"第 {i} 帧实验条件与报告头不同")
        times = [row[k] for k in ("read_ms", "taken_ms", "encoded_ms", "published_ms")]
        stages = [row["stages_ms"][k] for k in ("preprocess", "inference", "decode")]
        if (any(type(t) not in (int, float) or not isfinite(t) or t < 0 for t in times+stages)
                or any(type(row[k]) is not int or row[k] < 0 for k in ("processed","captured","dropped"))
                or sum(stages) > row["encoded_ms"] - row["taken_ms"] + .01
                or type(row["alarm"]) is not bool
                or (last and row["taken_ms"] < last["published_ms"])):
            raise ValueError(f"第 {i} 帧计数或计时异常")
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
    latency = sorted(r["encoded_ms"]-r["read_ms"] for r in measured)
    gaps = sorted(b["read_ms"]-a["read_ms"] for a, b in zip(measured, measured[1:]))
    windows = [measured[i:i+300] for i in range(0, n, 300)]
    return {"tier": header["tier"], "model_sha256": header["model_sha256"],
            "evidence": "v23" if strict else "legacy",
            "p50_ms": latency[ceil(.50*n)-1], "p99_ms": latency[ceil(.99*n)-1],
            "mean_ms": sum(latency)/n, "read_gap_p99_ms": gaps[ceil(.99*(n-1))-1],
            "window_fps": [round(1000*(len(w)-1)/(w[-1]["encoded_ms"]-w[0]["encoded_ms"]), 3)
                           for w in windows if len(w) > 1],
            "passed": 1000*(n-1)/elapsed >= 25 and latency[ceil(.95*n)-1] < 80,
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
    import hashlib
    digest = hashlib.sha256()
    try:
        with args.report.open("rb") as stream:
            raw = stream.readline()
            digest.update(raw)
            header = json.loads(raw)
            rows = []
            for raw in stream:
                digest.update(raw)
                rows.append(json.loads(raw))
        result = summarize(header, rows, args.warmup)
        result.update(report_sha256=digest.hexdigest(), conditions=header)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        parser.error(f"拒绝无效采样报告 {exc}")
