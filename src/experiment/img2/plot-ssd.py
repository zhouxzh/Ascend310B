"""从 Case2 的发布版校验记录重绘教材统计图。"""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
import seaborn as sns

OUT = Path(__file__).resolve().parent
DOC = OUT.parents[2] / "samples/case2/docs"
TIERS = ["8T", "20T"]
COLORS = ["#16589b", "#bf4b10"]
FONT = next(f for f in ["Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "SimHei"]
            if f in font_manager.get_font_names())
sns.set_theme(style="whitegrid", font=FONT, rc={
    "axes.edgecolor": "#354052", "axes.linewidth": 1, "grid.color": "#dee4ea",
    "xtick.labelsize": 11, "ytick.labelsize": 10.5, "axes.labelsize": 12,
})
accuracy = pd.read_csv(DOC / "10-coco500.csv").set_index(["model", "tier"], verify_integrity=True)
models = accuracy.index.unique("model")
expected = pd.MultiIndex.from_product([models, TIERS], names=["model", "tier"])
assert len(models) == 20 and accuracy.index.sort_values().equals(expected.sort_values())
assert accuracy.images.eq(500).all()


def read(name):
    frame = pd.read_csv(DOC / f"11-{name}.csv").set_index(["model", "tier"], verify_integrity=True)
    assert frame.index.sort_values().equals(expected.sort_values())
    return frame.loc[expected]


def label(name):
    return (name.replace("ssd300_resnet", "ResNet-").replace("ssd320_mobilenetv", "V")
            .replace("_", " ").replace("conv", "Conv").replace("hybrid", "Hybrid")
            .replace("large", "Large").replace("small", "Small").replace("medium", "Medium"))


labels = list(map(label, models))
y = np.arange(len(models))


def finish(fig, name):
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    for ax in fig.axes:
        for spine in ax.spines.values():
            spine.set_visible(True)
        ax.xaxis.label.set_horizontalalignment("center")
    fig.tight_layout(pad=.7, rect=(0, 0, 1, .91 if name == "operators" else 1))
    fig.savefig(OUT / f"ssd-{name}.png", dpi=200)
    plt.close(fig)


def rows(ax):
    ax.set_yticks(y, labels)
    ax.set_ylim(len(y) - .5, -.5)
    ax.set_ylabel("检测模型")


sizes = read("model-sizes")
sizes = read("model-sizes")
assert sizes.om_sha256.equals(accuracy.loc[expected].om_sha256)
mb = sizes[["onnx_bytes", "om_bytes"]] / 1e6
assert mb.round(1).groupby(level=0).nunique().eq(1).all().all()


def paired_bars(values, keys, order_by, xlabel, limit, fmt, name, step=50):
    data = pd.DataFrame(values, index=labels, columns=keys)
    if isinstance(order_by, str):
        data = data.sort_values(order_by, ascending=False, kind="stable")
    else:
        data = data.iloc[order_by]
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(143 / 25.4, 6.75))
    for ax, key, color in zip(axes, keys, COLORS):
        sns.barplot(data=data, x=key, y=data.index, orient="h", color=color,
                    saturation=.91, width=.61, ax=ax)
        ax.bar_label(ax.containers[0], fmt=fmt, padding=3, fontsize=10.5, color="#192d40")
        ax.set(xlim=(0, limit), xticks=range(0, limit + 1, step * 2), xlabel=key + "\n" + xlabel)
        ax.grid(axis="y", visible=False)
    axes[0].set_ylabel("检测模型")
    finish(fig, name)


paired_bars(mb.xs("8T", level="tier").round(1).values, ["ONNX", "OM"], "OM",
            "文件大小（MB）", 275, "%.1f", "sizes")

metrics = accuracy[["mAP", "AP50", "AP75"]] * 100
assert metrics.groupby(level=0).nunique().eq(1).all().all()
ap = metrics.xs("8T", level="tier").loc[models]
fig, axes = plt.subplots(1, 3, figsize=(143 / 25.4, 6.75), sharey=True)
for ax, metric, hue in zip(axes, ap.columns, ["#124d88", "#994008", "#006656"]):
    values = ap[[metric]]
    sns.heatmap(values, annot=True, fmt=".2f", cmap=sns.light_palette(hue, as_cmap=True),
                vmin=values[metric].min(), vmax=values[metric].max(), cbar=False,
                linewidths=.7, linecolor="white", yticklabels=labels, xticklabels=False,
                ax=ax, annot_kws={"fontsize": 11})
    ax.tick_params(axis="y", rotation=0)
    for text, color in zip(ax.texts, ax.collections[0].get_facecolors()):
        rgb = np.array(color[:3])
        linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        text.set_color("black" if linear @ [.2126, .7152, .0722] > .179 else "white")
    ax.set(xlabel=f"{metric}（%）", ylabel="")
axes[0].set_ylabel("检测模型")
finish(fig, "accuracy")

timing = read("msprof")
assert timing.sha256.equals(sizes.om_sha256) and timing.image.nunique() == 1
assert timing.tensor.groupby(level=0).nunique().eq(1).all()
assert np.allclose(timing.fps, 1000 / timing.host_ms)
latency = timing.device_ms.to_numpy().reshape(-1, 2)
order = np.argsort(-latency[:, 0], kind="stable")
paired_bars(latency, TIERS, order, "设备端平均迭代时间（ms）", 410, "%.2f", "latency")
paired_bars(timing.fps.to_numpy().reshape(-1, 2), TIERS, order,
            "同步推理吞吐率（帧/秒）", 180, "%.2f", "fps", step=30)

fig, axes = plt.subplots(2, 1, sharex=True, figsize=(143 / 25.4, 5.7))
ticks = [2, 5, 10, 20, 50, 100, 200, 500]
examples = {"V4 Hybrid Medium": (6.5, 28), "V3 Large 100": (57, 17)}
for ax, values, tier, color in zip(axes, latency.T, TIERS, COLORS):
    ax.set_xscale("log")
    ax.set_xticks(ticks, list(map(str, ticks)))
    ax.minorticks_off()
    ax.set(xlim=(2, 500), ylim=(5, 33), xlabel=f"{tier} 设备端平均迭代时间（ms）", ylabel="mAP（%）")
    ax.axvline(20, ls="--", lw=1.4, color="#495361")
    sns.scatterplot(x=values, y=ap.mAP.to_numpy(), ax=ax, color=color, s=52,
                    linewidth=.85, edgecolor="white", zorder=3)
    for key, position in examples.items():
        i = labels.index(key)
        xy = (values[i], ap.mAP.iloc[i])
        ax.scatter(*xy, marker="D", s=72, facecolor=color, edgecolor="#172332", zorder=4)
        ax.annotate(key, xy, xytext=position, textcoords="data", ha="center",
                    va="center", fontsize=10.5, color="#172332",
                    arrowprops=dict(arrowstyle="-", color="#495361", shrinkB=6))
axes[0].set_ylabel("mAP（%）")
finish(fig, "tradeoff")

ops = pd.read_csv(DOC / "11-operators.csv")
totals = ops.pivot(index=["model", "tier"], columns="op", values="total_us").fillna(0)
assert totals.index.sort_values().equals(expected.sort_values())
share = totals.div(totals.sum(axis=1), axis=0) * 100
main = ["Conv2D", "Cast", "TransData", "ConcatD"]
parts = share[main].copy()
parts["其他"] = share.drop(columns=main).sum(axis=1)
fig, axes = plt.subplots(1, 2, sharey=True, figsize=(143 / 25.4, 6.5))
rows(axes[0])
for ax, tier in zip(axes, TIERS):
    offset = np.zeros(len(models))
    for key, color in zip(parts, ["#205a90", "#ec9745", "#39a695", "#8265a5", "#cbd3dc"]):
        values = parts.xs(tier, level="tier").loc[models, key].values
        ax.barh(y, values, left=offset, label=key, color=color, height=.76, linewidth=0)
        offset += values
    ax.set(xlim=(0, 100), xlabel=f"{tier} 算子耗时占比（%）")
    ax.grid(axis="y", visible=False)
fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False,
           columnspacing=1.0, handlelength=1.4)
finish(fig, "operators")
