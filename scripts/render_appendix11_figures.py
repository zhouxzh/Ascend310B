"""由附录 11 的既有 JSON 数据重新生成印刷可读的统计图。"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "appendix" / "img9"
plt.rcParams.update({"font.family": "Noto Sans CJK SC", "font.size": 9, "axes.unicode_minus": False, "svg.fonttype": "none"})


def read(name):
    return json.loads((ASSETS / f"{name}.json").read_text(encoding="utf-8"))


def save(fig, name):
    fig.savefig(ASSETS / f"{name}.png", dpi=300, facecolor="white")
    fig.savefig(ASSETS / f"{name}.svg", facecolor="white")
    plt.close(fig)


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", alpha=0.22)
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", labelsize=8)


def gate_summary():
    data = read("coco-gate-summary")
    fig, ax = plt.subplots(figsize=(5.6, 2.6), layout="constrained")
    y = [1, 0]
    passed = [data["performance_passed"], data["numerical_passed"]]
    other = [data["performance_failed"], data["numerical_failed"]]
    ax.barh(y, passed, color="#277e71", height=0.38, label="通过")
    ax.barh(y, other, left=passed, color="#d49132", height=0.38, label="中断或未通过")
    for row, a, b in zip(y, passed, other):
        ax.text(a / 2, row, str(a), va="center", ha="center", color="white", fontweight="bold")
        ax.text(161.5, row, f"{a} / {b}", va="center", fontsize=8)
    ax.set_yticks(y, ["性能路径", "原始数值比较"])
    ax.set_xlim(0, 184)
    ax.set_xlabel("路径数（右侧为通过 / 中断或未通过）")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=8)
    style(ax)
    save(fig, "coco-gate-summary")


def precision():
    data = read("coco-precision-representatives")
    rows = data["models"]
    fig, ax = plt.subplots(figsize=(5.6, 4.3), layout="constrained")
    y = np.arange(len(rows)); height = 0.35
    for offset, key, color, title in [(-height / 2, "fp32", "#3e6fa5", "FP32"), (height / 2, "mixed_fp16", "#d49132", "混合 FP16")]:
        vals = [row[key] for row in rows]
        ax.barh(y + offset, vals, height, color=color, label=title)
        for pos, val in zip(y + offset, vals):
            ax.text(val + 1, pos, f"{val:.2f}", va="center", fontsize=7.5)
    ax.set_yticks(y, [row["model"] for row in rows]); ax.invert_yaxis()
    ax.set_xlim(0, 104); ax.set_xlabel("模型执行速度（FPS，按 P50 换算）")
    ax.legend(loc="lower right", ncol=2, frameon=False, fontsize=8)
    style(ax)
    save(fig, "coco-precision-representatives")


def tiers():
    data = read("coco-tier-representatives")
    rows = data["models"]
    fig, ax = plt.subplots(figsize=(5.6, 3.8), layout="constrained")
    y = np.arange(len(rows)); height = 0.18
    series = [("20t_fp32", "#3e6fa5", "20T FP32"), ("20t_mixed_fp16", "#d49132", "20T 混合 FP16"), ("8t_fp32", "#80a9c8", "8T FP32"), ("8t_mixed_fp16", "#8d6a9f", "8T 混合 FP16")]
    for i, (key, color, title) in enumerate(series):
        vals = [row[key] for row in rows]; pos = y + (i - 1.5) * height
        ax.barh(pos, vals, height, color=color, label=title)
        for ordinate, val in zip(pos, vals):
            ax.text(val + 0.6, ordinate, f"{val:.2f}", va="center", fontsize=7.5)
    ax.set_yticks(y, [row["model"] for row in rows]); ax.invert_yaxis()
    ax.set_xlim(0, 78); ax.set_xlabel("模型执行速度（FPS，按 P50 换算）")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=8)
    style(ax)
    save(fig, "coco-tier-representatives")


if __name__ == "__main__":
    gate_summary()
    precision()
    tiers()
