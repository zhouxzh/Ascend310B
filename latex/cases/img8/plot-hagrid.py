"""从双板原始汇总绘制两幅 HaGRIDv2 精度对照图。"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import seaborn as sns

OUT = Path(__file__).resolve().parent
DOC = OUT.parents[2] / "samples/case8/docs/10-hagrid-nms.md"
MODES = {"none": "免 NMS", "global": "统一 NMS", "class": "按类别 NMS"}


def render(rows, task):
    keys = [(size + "_" + task, tier, mode) for size in "nx"
            for tier in ("8T", "20T") for mode in MODES]
    metrics = ("precision", "recall", "ap50", "ap")
    values = [[100 * float(rows[k][m]) for m in metrics] for k in keys]
    fig, ax = plt.subplots(figsize=(143 / 25.4, 4.8))
    sns.heatmap(values, ax=ax, annot=True, fmt=".2f", cbar=False, vmin=80, vmax=100,
                cmap=sns.light_palette("#155579", as_cmap=True), linewidths=.8, linecolor="white",
                xticklabels=["Precision", "Recall", "mAP50", "mAP50–95"],
                yticklabels=[f"{name[0]}  ·  {board}  ·  {MODES[mode]}" for name, board, mode in keys])
    for label in ax.texts:
        label.set_color("#102C41" if float(label.get_text()) < 92 else "white")
    ax.tick_params(axis="both", labelrotation=0)
    ax.set_xlabel("检测指标（%）", loc="center")
    ax.set_ylabel("模型规模、板型和后处理方式")
    for y in (3, 6, 9):
        ax.axhline(y, color="#27465D" if y == 6 else "#93ABBA", lw=1.5 if y == 6 else .9)
    for edge in ax.spines.values():
        edge.set(visible=True, color="#344D63", linewidth=1)
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout()
    fig.savefig(OUT / f"gesture-hagrid-{task}.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    block = DOC.read_text(encoding="utf-8").split("```csv\n", 1)[1].split("```", 1)[0]
    data = list(csv.DictReader(block.splitlines()))
    records = {(r["model"], r["board"], r["mode"]): r for r in data}
    if len(data) != 24 or len(records) != 24:
        raise ValueError("需要两板、四模型、三种后处理的完整结果")
    sns.set_theme(style="whitegrid", font="Microsoft YaHei")
    for task in ("gestures", "hands"):
        render(records, task)
