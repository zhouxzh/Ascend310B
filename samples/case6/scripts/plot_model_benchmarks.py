"""Render the Case 6 textbook charts from the measured engineering tables."""

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager


CASE = Path(__file__).resolve().parents[1]
REPORT = CASE / "docs" / "15-r550-npu-multisensor-model-plan.md"
OUTPUT = CASE.parents[1] / "src" / "experiment" / "img6"
SOURCE = REPORT.read_text(encoding="utf-8")
COLORS = ["#2468a2", "#d77b2a", "#25816c"]
PRINT_WIDTH_MM = 143
# Matplotlib uses 72 points per inch; the book uses 72.27 TeX points per inch.
PRINT_FONT_PT = 10.5 * 72 / 72.27


def table(header):
    lines = SOURCE.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header)) + 2
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def numbers(cell):
    return [float(value) for value in re.findall(r"\d+(?:\.\d+)?", cell)]


def pair(cell):
    return [float(value.strip()) if value.strip() != "—" else np.nan
            for value in cell.split("/")]


def short_name(name):
    name = name.split("（654 张）")[0].split("（5050 张）")[0]
    name = name.split("（23524 张）")[0].split("（113 张")[0]
    name = name.split("（6920 帧）")[0].split("（68 房间）")[0]
    name = name.replace("ClearGrasp real-test", "ClearGrasp")
    name = name.replace(" 640×480", "") if "NYUv2" not in name or "EMSANet" in name else name
    return name.replace("PointNet++ GatherElements", "PointNet++").replace(
        "PointNet++ 独立 20T b6d4d", "PointNet++ (b6d4d)")


def compact_comparison_chart(filename, headers, colors, groups, left_margin, references=(),
                             row_height_in=0.255):
    """Render at final textbook width, with equal-size text and compact metric tracks."""
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties

    width_in = PRINT_WIDTH_MM / 25.4
    label_width = width_in * 72 * left_margin - 8
    font = FontProperties(family=plt.rcParams["font.family"], size=PRINT_FONT_PT)

    def wrap_label(label):
        if " · " in label and TextPath((0, 0), label, prop=font).get_extents().width > label_width:
            model, metric = label.rsplit(" · ", 1)
            return wrap_label(model) + "\n" + metric
        lines = [""]
        for fragment in re.findall(r"[\u3400-\u9fff]|\s+|[^\s\u3400-\u9fff]+", label):
            candidate = lines[-1] + fragment
            if lines[-1] and TextPath((0, 0), candidate, prop=font).get_extents().width > label_width:
                lines.append(fragment.lstrip())
            else:
                lines[-1] = candidate
        return "\n".join(lines)

    prepared = []
    total = 0
    for title, labels, data, scales, decimals in groups:
        if title:
            prepared.append((title, None, None, None, 1.05))
            total += 1.05
        for label, values in zip(labels, data):
            label = wrap_label(label)
            height = max(1.0, 0.68 * (label.count("\n") + 1) + 0.15)
            prepared.append((label, values, scales, decimals, height))
            total += height
    header_height = 0.62 if len(headers) == 4 else 0.46
    fig, ax = plt.subplots(figsize=(width_in, total * row_height_in + header_height + 0.04))
    fig.subplots_adjust(left=left_margin, right=0.99, top=1 - header_height / fig.get_figheight(),
                        bottom=0.035 / fig.get_figheight())
    ax.set_xlim(0, len(headers))
    ax.set_ylim(total, 0)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)

    for column, (header, color) in enumerate(zip(headers, colors)):
        if len(headers) == 4:
            header = re.sub(r" (\([^)]+\))$", r"\n\1", header)
        ax.text(column + 0.50, -0.12, header, color=color, ha="center", va="bottom",
                fontsize=PRINT_FONT_PT, fontweight="bold", clip_on=False)

    row = 0
    for index, (label, values, scales, decimals, height) in enumerate(prepared):
        center = row + height / 2
        if values is None:
            ax.text(0.07 - left_margin * len(headers) / (0.99 - left_margin), center,
                    label, ha="left", va="center", fontweight="bold",
                    fontsize=PRINT_FONT_PT, color="#25364a", clip_on=False)
            ax.hlines(row + height, 0, len(headers), color="#dce3ea", linewidth=0.8)
        else:
            ax.text(-0.045, center, label, ha="right", va="center", fontsize=PRINT_FONT_PT,
                    color="#25364a", clip_on=False, linespacing=1.05)
            if index % 2 == 0:
                ax.axhspan(row, row + height, color="#f5f7fa", zorder=0)
            for column, (value, scale, color, digits) in enumerate(zip(values, scales, colors, decimals)):
                track_start = column + 0.10
                track_width = 0.80
                track_y = center + 0.31
                ax.barh(track_y, track_width, left=track_start, height=0.11, color="#e2e8ef", zorder=1)
                if np.isfinite(value):
                    ax.barh(track_y, track_width * min(value / scale, 1), left=track_start,
                            height=0.11, color=color, zorder=2)
                    shown = f"{value:.{digits}f}"
                else:
                    shown = "—"
                ax.text(column + 0.50, center - 0.09, shown, va="center", ha="center",
                        fontsize=PRINT_FONT_PT, color="#25364a")
        row += height
    for column, scale, reference in references:
        x = column + 0.10 + 0.80 * reference / scale
        ax.vlines(x, 0, total, color="#657180", linestyle="--", linewidth=0.8, zorder=3)
    fig.savefig(OUTPUT / filename, dpi=200, facecolor="white")
    plt.close(fig)


def synchronization_chart(labels, barrier, share, speedup):
    """Place both barrier times, the share and acceleration on one aligned row."""
    labels = [label.replace("（20T ", " (").replace("）", ")") for label in labels]
    data = np.column_stack((barrier, share, speedup))
    compact_comparison_chart(
        "npu-barrier-speedup.png",
        ["8T\nBARRIER (ms)", "20T\nBARRIER (ms)", "20T\n占比 (%)", "20T / 8T\n加速比 (×)"],
        [COLORS[0], COLORS[1], COLORS[1], COLORS[1]],
        [("", labels, data, [30, 30, 30, 2.5], [3, 3, 1, 2])],
        left_margin=0.30, references=[(3, 2.5, 2.5)],
    )


def main():
    fonts = {font.name for font in font_manager.fontManager.ttflist}
    for font in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei"):
        if font in fonts:
            plt.rcParams["font.family"] = font
            break
    else:
        raise RuntimeError("A Chinese font is required to render the textbook charts")
    plt.rcParams["axes.unicode_minus"] = False

    om = [row for row in table("| 模型配置 | OM MB") if "ResNet18" not in row[0]]
    labels = [short_name(row[0]) for row in om]
    sizes = np.array([pair(row[1]) for row in om])
    delays = np.array([[numbers(row[i]) if row[i] != "—" else [np.nan] * 3
                        for i in (2, 3)] for row in om])
    npu_colors = COLORS[:2] * 2
    compact_comparison_chart(
        "npu-conversion-fixed.png",
        ["8T\nOM (MB)", "20T\nOM (MB)", "8T\n含拷贝 (ms)", "20T\n含拷贝 (ms)"],
        npu_colors,
        [("", labels, np.column_stack((sizes, delays[:, :, 0])), [150, 150, 450, 450], [2, 2, 1, 1])],
        left_margin=0.32,
    )
    compact_comparison_chart(
        "npu-resident-msprof.png",
        ["8T\n预载输入 (ms)", "20T\n预载输入 (ms)", "8T\nmsProf (ms)", "20T\nmsProf (ms)"],
        npu_colors,
        [("", labels, np.column_stack((delays[:, :, 1], delays[:, :, 2])), [450] * 4, [1] * 4)],
        left_margin=0.32,
    )

    dataset = table("| 模型与评价数据 | 8T 质量")
    labels = [short_name(row[0]) for row in dataset]
    values = [[numbers(cell.split("mIoU ")[-1]) if cell != "—" else [] for cell in row[1:]]
              for row in dataset]
    # The AP threshold is part of the label in the first hardware column.
    for index, row in enumerate(dataset):
        if row[0].startswith(("DROW3", "DR-SPAAM")):
            values[index][0] = numbers(row[1].split(" m ", 1)[1])
    hardware = ["8T", "20T", "5090D"]
    latency = np.array([[cell[-1] if cell else np.nan for cell in row] for row in values])
    compact_comparison_chart(
        "npu-dataset-latency.png", [f"{tier}\n延迟 (ms)" for tier in hardware], COLORS,
        [("", labels, latency, [450] * 3, [2] * 3)], left_margin=0.34,
    )

    rgbd_metrics, depth_metrics, scene_metrics = [], [], []
    for index, row in enumerate(dataset):
        name = row[0]
        if name.startswith(("ESANet", "EMSANet")):
            rgbd_metrics.append((index, 0, "mIoU"))
            if name.startswith("EMSANet"):
                rgbd_metrics.append((index, 1, "PQ"))
        elif name.startswith(("DFNet", "FDCT")):
            depth_metrics.extend([(index, 0, "MAE"), (index, 1, "RMSE")])
        elif name.startswith(("DROW3", "DR-SPAAM")):
            scene_metrics.extend([(index, 0, "AP 0.3 m"), (index, 1, "AP 0.5 m")])
        elif name.startswith("PointNet"):
            scene_metrics.extend([(index, 0, "mIoU"), (index, 1, "点准确率")])
        else:
            raise ValueError(f"Unrecognized evaluation row: {name}")
    groups = [("(a) RGB-D 语义与全景分割", rgbd_metrics, "%", 100),
              ("(b) 深度补全", depth_metrics, "mm", 40),
              ("(c) 人员检测与三维点云分割", scene_metrics, "%", 100)]
    accuracy_panels = []
    for title, metrics, unit, scale in groups:
        names = [f"{labels[row]} · {metric}" for row, _, metric in metrics]
        data = np.array([[cell[column] if cell else np.nan for cell in values[row]]
                         for row, column, _ in metrics])
        group_title = f"{title}（0–{scale} {unit}）"
        accuracy_panels.append((group_title, names, data, [scale] * 3, [2] * 3))
    compact_comparison_chart("npu-dataset-accuracy.png", hardware, COLORS[:3],
                             accuracy_panels, left_margin=0.44, row_height_in=0.215)

    ops = [row for row in table("| 模型 | Conv2D（8T→20T，ms）") if "ResNet18" not in row[0]]
    runtime = [row for row in table("| 同模型配置 | AI_CORE（8T→20T）") if "ResNet18" not in row[0]]
    occupancy = [row for row in table("| 同模型配置 | 8T AI_CORE / Vector") if "ResNet18" not in row[0]]
    assert [row[0] for row in ops] == [row[0] for row in runtime] == [row[0] for row in occupancy]
    labels = [row[0].replace("（20T ", " (").replace("）", ")") for row in ops]
    conv = np.array([numbers(row[1]) for row in ops])
    vector = np.array([numbers(row[2]) for row in runtime])
    barrier = np.array([numbers(row[4]) for row in runtime])
    share = [numbers(row[3])[0] for row in occupancy]
    speedup = [numbers(row[-1])[0] for row in runtime]
    compact_comparison_chart(
        "npu-operator-time.png",
        ["8T\nConv2D (ms)", "20T\nConv2D (ms)", "8T\nAI Vector (ms)", "20T\nAI Vector (ms)"],
        npu_colors,
        [("", labels, np.column_stack((conv, vector)), [225] * 4, [2] * 4)], left_margin=0.32,
    )
    synchronization_chart(labels, barrier, share, speedup)


if __name__ == "__main__":
    main()
