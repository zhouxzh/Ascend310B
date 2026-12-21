"""从板端计分摘要绘制指标和公开样本的检测结果。"""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import seaborn as sns

OUT = Path(__file__).resolve().parent
DOC = OUT.parents[2] / "samples/case8/docs/09-gesture-accuracy.md"


def block(kind):
    return DOC.read_text(encoding="utf-8").split("```" + kind + "\n", 1)[1].split("```", 1)[0]


def metrics():
    rows = {(r["model"], r["board"]): r for r in csv.DictReader(block("csv").splitlines())}
    order = [(size + "_" + task, board) for task in ("gestures", "hands")
             for size in ("n", "x") for board in ("8T", "20T")]
    values = [[float((Decimal(rows[key][col]) * 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)) for col in ("precision", "recall", "ap50", "ap")]
              for key in order]
    fig, ax = plt.subplots(figsize=(143 / 25.4, 3.8))
    sns.heatmap(values, ax=ax, annot=True, fmt=".2f", cbar=False, vmin=0, vmax=100,
                cmap=sns.light_palette("#165178", as_cmap=True), linewidths=1, linecolor="white",
                xticklabels=["Precision", "Recall", "mAP50", "mAP50–95"],
                yticklabels=[f"{m}  ·  {b}" for m, b in order])
    ax.tick_params(axis="both", labelrotation=0)
    ax.set(xlabel="检测指标（%）", ylabel="YOLOv10 模型与板型")
    for y in (2, 4, 6):
        ax.axhline(y, color="#344D63" if y == 4 else "#91A6B5", lw=1.3 if y == 4 else .8)
    for edge in ax.spines.values():
        edge.set(visible=True, color="#344D63", linewidth=1)
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout()
    fig.savefig(OUT / "gesture-accuracy.png", dpi=175)
    plt.close(fig)


def examples(folder):
    data = json.loads(block("json"))
    fig = plt.figure(figsize=(9.25, 4.9))
    grid = fig.add_gridspec(2, 2, width_ratios=[1, .89])
    axes = [fig.add_subplot(grid[:, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, 1])]
    for ax, (key, item) in zip(axes, data.items()):
        path = folder / (key + ".jpg")
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(path)
        im = plt.imread(path)
        ax.imshow(im, extent=(0, im.shape[1], im.shape[0], 0))
        ax.set_axis_off()
        for _, x, y, u, v in item["gt"]:
            ax.add_patch(Rectangle((x, y), u-x, v-y, fill=False, ec="#FFAC19", lw=2, ls="--"))
        for label, score, x, y, u, v in item["pred"]:
            ax.add_patch(Rectangle((x, y), u-x, v-y, fill=False, ec="#007298", lw=2))
            ax.text(min(x, im.shape[1]-229), y-5, f"{label} {score:.3f}", fontsize=11,
                    color="white", va="bottom", bbox=dict(facecolor="#004961", edgecolor="none", pad=2))
        ax.set(xlim=(0, im.shape[1]), ylim=(im.shape[0], 0))
    fig.tight_layout(pad=.25)
    fig.savefig(OUT / "gesture-predictions.jpg", dpi=155, pil_kwargs={"quality": 94})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path)
    args = parser.parse_args()
    sns.set_theme(style="whitegrid", font="Microsoft YaHei")
    metrics()
    if args.images:
        examples(args.images)
