"""从双板复测记录绘制相同问题下的响应时间。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import pandas as pd
import seaborn as sns

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "samples/case9/docs/04-validation-and-limitations.md"
BOARDS = ["8T", "20T"]
COLORS = ["#265C96", "#B95017"]


def measurements():
    section = SOURCE.read_text(encoding="utf8").split("## 双板同题复测（", 1)[1]
    short, rest = section.split("### 中文长回答", 1)
    rows = []
    for line in short.splitlines():
        if not line.startswith("| Qwen"):
            continue
        name, *values = [s.strip() for s in line.strip("|").split("|")]
        if not all(" / " in v for v in values[:2]):
            continue
        for board, pair in zip(BOARDS, values[:2]):
            rows.append([name.removesuffix("-Instruct").removesuffix("-Chat"),
                         board, *map(float, pair.split(" / "))])
    long = []
    for line in rest.split("### 默认模型", 1)[0].splitlines():
        if line.startswith(("| 8T |", "| 20T |")):
            board, first, total, count, _ = [s.strip() for s in line.strip("|").split("|")]
            if count != "128":
                raise ValueError("需核对长回答的实际生成长度")
            long.append(["Qwen2.5-1.5B", board, float(first), float(total)])
    if len(rows) != 10 or len(long) != 2:
        raise ValueError("需核对双板复测记录")
    return rows, long


def draw(rows, name, limits, height):
    fields = ["首段文字耗时（秒）", "请求总耗时（秒）"]
    data = pd.DataFrame(rows, columns=["模型", "开发板", *fields])
    fig, axes = plt.subplots(1, 2, figsize=(143 / 25.4, height), sharey=True)
    for i, (ax, field, limit) in enumerate(zip(axes, fields, limits)):
        sns.barplot(data=data, x=field, y="模型", hue="开发板", hue_order=BOARDS,
                    palette=COLORS, saturation=1, errorbar=None, width=.74, gap=.10, ax=ax)
        for bars in ax.containers:
            ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=10.5 * 72 / 72.27)
        ax.set(xlim=(0, limit), ylabel="", xlabel=field)
        ax.set_xticks([[0, 1, 2, 3], [0, 2, 4, 6]][i] if len(rows) > 2 else [[0, 5, 10, 15], [0, 100, 200, 300]][i])
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color="#DCE2E9", linewidth=.8)
        ax.tick_params(length=0)
        ax.legend_.remove()
        for spine in ax.spines.values():
            spine.set_visible(True)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, borderaxespad=.1)
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout(pad=.55, w_pad=1.2, rect=(0, 0, 1, 1-.52/height))
    fig.savefig(HERE / f"{name}.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if f in fonts)
    sns.set_theme(style="whitegrid", font=font, font_scale=1.40, rc={"axes.edgecolor": "#475569"})
    short, long = measurements()
    draw(short, "short-boards", (3.25, 6.1), 3.7)
    draw(long, "long-boards", (17, 400), 2.75)
