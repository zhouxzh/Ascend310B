"""从双板汇总数据重绘 Case3 性能图。"""

import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

CASE = Path(__file__).resolve().parents[1]
DATA = CASE / "docs" / "performance"
OUT = CASE.parents[1] / "src" / "experiment" / "img3"
PIANO = {
    "gru_ir_96_64": "GRU + IR",
    "gru_ir_fullwet_96_64": "GRU + IR（全湿声）",
    "film_fdn_128_96": "FiLM + FDN",
    "film_ir_fullwet_96_64": "FiLM + IR（全湿声）",
}
MIDI = {
    "expression_context_forward_notes32": "表情正向上下文",
    "expression_context_backward_notes32": "表情反向上下文",
    "expression_decode_notes32": "表情解码",
    "synthesis_precondition_frames64": "合成预处理",
    "synthesis_context_forward_frames64": "合成正向上下文",
    "synthesis_context_backward_frames64": "合成反向上下文",
    "synthesis_f0_decode_frames64": "基频解码",
    "synthesis_timbre_frames65536": "音色预测",
}


def draw(rows, name, ylabel, xlabel, order):
    fig, ax = plt.subplots(figsize=(143 / 25.4, 1.35 + 0.38 * len(order)))
    sns.barplot(
        data=pd.DataFrame(rows),
        x="value",
        y="label",
        hue="tier",
        order=order,
        hue_order=["8T", "20T"],
        palette=["#22699e", "#d47725"],
        saturation=1,
        errorbar=None,
        ax=ax,
    )
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(r["value"] for r in rows) * 1.19)
    for bars in ax.containers:
        ax.bar_label(
            bars, fmt="%.2f" if name == "midi" else "%.3f", padding=3, fontsize=9
        )
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=2, frameon=False)
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#505b66")
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout()
    fig.savefig(OUT / f"{name}-performance.png", dpi=200)
    plt.close(fig)


def main():
    sns.set_theme(
        style="whitegrid",
        font=os.getenv("CASE3_FONT", "Microsoft YaHei"),
        rc={"axes.unicode_minus": False, "axes.linewidth": 0.9},
    )
    piano, vst, midi, records, timing = [], [], [], [], []
    for tier in ("8T", "20T"):
        data = json.loads((DATA / f"{tier}.json").read_bytes())
        for row in data["models"]:
            stem = Path(row["path"]).stem
            if stem.startswith("midi_ddsp_v2_synthesis_timbre_"):
                for metric, label in [
                    ("device_ms", "设备迭代"),
                    ("task_sum_ms", "任务执行累计"),
                    ("internal_wait_ms", "任务间等待累计"),
                ]:
                    timing.append(dict(tier=tier, label=label, value=row[metric]))
            top = max(row["op_us"], key=row["op_us"].get)
            records.append(
                {
                    "tier": tier,
                    "model": stem,
                    **dict(zip(("p50_ms", "p95_ms", "p99_ms"), row["host_ms"])),
                    "msprof_device_p50_ms": row["device_ms"],
                    "top_op_type": top,
                    "top_op_total_us_per_iteration": row["op_us"][top],
                    "sha256": row["sha256"],
                }
            )
            if stem.startswith("ddsp_piano_"):
                key = stem.removeprefix("ddsp_piano_").split("-")[0]
                piano.append(dict(tier=tier, label=PIANO[key], value=row["host_ms"][1]))
            elif stem.endswith("_mixed_float16") and stem[0].isupper():
                vst.append(
                    dict(tier=tier, label=stem.split("_")[0], value=row["host_ms"][1])
                )
        elapsed = {
            key.removeprefix("midi_ddsp_v2_"): v["mean"] * v["count"]
            for key, v in data["midi"].items()
        }
        assert set(elapsed) == set(MIDI)
        for component, ms in elapsed.items():
            midi.append(
                dict(
                    tier=tier,
                    label=MIDI[component],
                    value=100 * ms / sum(elapsed.values()),
                )
            )
    assert len(piano) == 8 and len(vst) == 22
    assert len(records) == 64
    pd.DataFrame(records).to_csv(DATA / "ddsp.csv", index=False, lineterminator="\n")
    assert len(timing) == 6
    draw(
        timing,
        "timbre",
        "计时项",
        "单次耗时中位数（ms）",
        ["设备迭代", "任务执行累计", "任务间等待累计"],
    )
    draw(piano, "piano", "钢琴控制网络", "单次执行耗时 P95（ms）", list(PIANO.values()))
    draw(
        vst,
        "vst",
        "Control 音色",
        "单次执行耗时 P95（ms）",
        sorted({r["label"] for r in vst}),
    )
    draw(
        midi,
        "midi",
        "MIDI-DDSP 组件",
        "占八个组件推理总耗时的比例（%）",
        list(MIDI.values()),
    )


if __name__ == "__main__":
    main()
