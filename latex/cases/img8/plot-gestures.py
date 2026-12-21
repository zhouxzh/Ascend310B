"""从工程文档内的双板实测汇总绘图，无需下载模型或样本图。"""
import csv
import io
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

OUT = Path(__file__).resolve().parent
DOC = OUT.parents[2] / "samples/case8/docs/08-native-model-checks.md"
MODELS = ["n_gestures", "n_hands", "x_gestures", "x_hands"]
BOARDS = ("8T", "20T")
PRINT_FONT = 10.5 * 72 / 72.27


def data():
    block = DOC.read_text(encoding="utf-8").split("```csv\n", 1)[1].split("```", 1)[0]
    rows = list(csv.DictReader(io.StringIO(block)))
    records = {(row["board"], row["model"]): row for row in rows}
    if len(rows) != 8 or len(records) != 8:
        raise ValueError("需要两块板各四项独立测量")
    return records


def render(records, metric, label, filename, decimals):
    fig, ax = plt.subplots(figsize=(143 / 25.4, 3.3))
    x = np.arange(len(MODELS))
    for i, board in enumerate(BOARDS):
        values = [float(records[board, model][metric]) for model in MODELS]
        bars = ax.bar(x + (i - 0.5) * 0.37, values, 0.34, label=board,
                      color=("#3E7099", "#D77A36")[i], edgecolor="#36485B", linewidth=0.65)
        ax.bar_label(bars, fmt=f"%.{decimals}f", fontsize=PRINT_FONT,
                     padding=3 + (12 * i if decimals == 4 else 0))
    ax.set_xticks(x, MODELS)
    ax.set_xlabel("YOLOv10模型", loc="center")
    ax.set_ylabel(label)
    ax.set_ylim(0, ax.get_ylim()[1] * (1.22 if decimals == 4 else 1.13))
    ax.grid(False, axis="x")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=2, fontsize=PRINT_FONT, frameon=False)
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#394C5A")
        spine.set_linewidth(0.9)
    fig.tight_layout()
    fig.savefig(OUT / filename, dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    sns.set_theme(style="whitegrid", font="Microsoft YaHei", rc={
        "font.size": PRINT_FONT, "axes.labelsize": PRINT_FONT,
        "xtick.labelsize": PRINT_FONT, "ytick.labelsize": PRINT_FONT,
    })
    rows = data()
    render(rows, "delta", "最高分平均绝对差（百分点）", "gesture-delta.png", 4)
    render(rows, "p50", "推理调用耗时 P50（ms）", "gesture-p50.png", 2)
    render(rows, "p95", "推理调用耗时 P95（ms）", "gesture-p95.png", 2)
