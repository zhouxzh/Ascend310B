"""根据 msprof 迭代结束时间核对各模型算子归属，并合并基线与整曲渲染统计。"""

from pathlib import Path
from decimal import Decimal
from bisect import bisect_left
from collections import Counter
import numpy as np
import csv
import json
import sys


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        yield from csv.DictReader(stream)


def report(origin):
    # 允许仅补采 msprof，保留同一组原始无采集基线。
    folder = origin / "retry" if (origin / "retry").is_dir() else origin
    base = [
        json.loads(line) for line in (origin / "base.jsonl").read_bytes().splitlines()
    ]
    prof = [
        json.loads(line) for line in (folder / "prof.jsonl").read_bytes().splitlines()
    ]
    assert len(base) == len(prof) == 4
    (steps,) = folder.glob("PROF_*/mindstudio_profiler_output/step_trace_*.csv")
    (ops,) = steps.parent.glob("op_summary_*.csv")
    samples = list(read(steps))
    assert len(samples) == 60
    ids = {str(x["model"]) for x in prof}
    assert ids == {s["Model ID"] for s in samples} and len(ids) == 4
    end = [Decimal(s["Iteration End(us)"].strip()) for s in samples]
    assert all(a < b for a, b in zip(end, end[1:]))
    costs = [Counter() for _ in samples]
    waits = [0.0 for _ in samples]
    counts = Counter()
    for op in read(ops):
        i = bisect_left(end, Decimal(op["Task Start Time(us)"].strip()))
        assert i < len(samples) and samples[i]["Model ID"] == op["Model ID"], (
            i,
            op["Model ID"],
        )
        costs[i][op["OP Type"]] += float(op["Task Duration(us)"])
        # 首条记录的等待时间可能跨越两次调用，单独排除。
        if counts[i]:
            waits[i] += float(op["Task Wait Time(us)"])
        counts[i] += 1
    for a, b in zip(base, prof):
        assert a["sha"] == b["sha"] and a["path"] == b["path"]
        assert (
            len(a["times"]) == 150
            and len(b["times"]) == 5
            and len(a["warm"]) == len(b["warm"]) == 10
        )
        ix = [i for i, s in enumerate(samples) if s["Model ID"] == str(b["model"])]
        assert (
            len(ix) == 15 and len(set(counts[i] for i in ix)) == 1 and counts[ix[0]] > 0
        )
        ix = ix[10:]
        device = [float(samples[i]["Iteration Time(us)"]) / 1000 for i in ix]
        values = np.array(a["times"] + device)
        assert np.isfinite(values).all() and min(values) > 0
        tasks = sum((costs[i] for i in ix), Counter())
        yield dict(
            path=a["path"],
            sha256=a["sha"],
            host_ms=np.percentile(a["times"], [50, 95, 99]).round(6).tolist(),
            run_p50_ms=np.median(np.reshape(a["times"], (3, 50)), axis=1)
            .round(6)
            .tolist(),
            device_ms=round(float(np.median(device)), 6),
            task_sum_ms=round(
                float(np.median([sum(costs[i].values()) for i in ix])) / 1000, 6
            ),
            internal_wait_ms=round(float(np.median([waits[i] for i in ix])) / 1000, 6),
            tasks=counts[ix[0]],
            op_us={k: round(v / 5, 5) for k, v in tasks.most_common()},
            profile=steps.parent.parent.name,
        )


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        sys.exit("python tools/summarize_ddsp_om.py docs/evidence/RUN")
    root = Path(sys.argv[1]).resolve()
    case = root.parents[1]
    manifest = json.loads((case / "models/manifest.json").read_bytes())
    tier = (case / "models/.active-tier").read_text().strip()
    expected = {
        row["path"]: row["sha256"]
        for row in manifest["files"]
        if row.get("tier") == tier and row["path"].endswith(".om")
    }
    result = []
    for first in range(0, len(expected), 4):
        result.extend(report(root / str(first)))
    assert len(result) == len(expected) == {"8T": 40, "20T": 24}[tier]
    assert {r["path"]: r["sha256"] for r in result} == expected

    def write_summary():
        midi = json.loads((root / "midi.json").read_bytes())
        components = midi["component_timings_ms"]
        assert len(components) == 8 and all(v["count"] > 0 for v in components.values())
        assert midi["instrument_id"] == 0 and midi["duration_seconds"] > 0
        (root / "summary.json").write_text(
            json.dumps(
                dict(
                    revision=manifest["revision"],
                    tier=tier,
                    models=sorted(result, key=lambda x: x["path"]),
                    midi=components,
                    render_s=midi["render_wall_seconds"],
                    audio_s=midi["duration_seconds"],
                ),
                allow_nan=False,
                indent=2,
            )
        )

    write_summary()
