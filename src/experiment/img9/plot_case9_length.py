"""绘制 20T 上 Qwen2-1.5B 的强制生成耗时。"""
from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import seaborn as sns

HERE = Path(__file__).resolve().parent


def main():
    source = HERE.parents[2] / "samples/case9/docs/04-validation-and-limitations.md"
    data = re.findall(r"^\| (64|128|192) \| \1 \| .*? \| ([\d.]+) s \|", source.read_text(encoding="utf8"), re.M)
    if [n for n, _ in data] != ["64", "128", "192"]:
        raise ValueError("请核对 Qwen2-1.5B 长输出记录")
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if f in fonts)
    sns.set_theme(style="whitegrid", font=font, rc={"axes.edgecolor": "#475569"})
    fig, ax = plt.subplots(figsize=(143 / 25.4, 2.85))
    x = [int(n) for n, _ in data]
    y = [float(t) for _, t in data]
    sns.lineplot(x=x, y=y, marker="o", color="#225787", linewidth=2, ax=ax)
    for n, t in zip(x, y):
        ax.annotate(f"{t:.3f}", (n, t), xytext=(0, 7), textcoords="offset points", ha="center")
    ax.set(xlabel="实际生成长度（token）", ylabel="请求耗时（秒）",
           xticks=x, xlim=(42, 214), ylim=(0, 290), yticks=range(0, 251, 50))
    for spine in ax.spines.values():
        spine.set_visible(True)
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout()
    fig.savefig(HERE / "length.png", dpi=240)
    plt.close(fig)


if __name__ == "__main__":
    main()
