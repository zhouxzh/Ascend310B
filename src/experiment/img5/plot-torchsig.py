"""从两套经 download_case_models.py 校验的 TorchSig 包绘制单窗口耗时。"""
import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import font_manager
import seaborn as sns


def measure(root, tier):
    filename = "torchsig_yolo11_b1_mix_headkeep.accepted_v3.manifest.json"
    manifest = root / filename
    if not manifest.is_file():
        manifest = root / "generated" / "inference" / tier / filename
    data = json.loads(manifest.read_text(encoding="utf-8"))
    test = data["admission"]
    if (data["conversion"]["tier"] != tier or test["status"] != "accepted"
            or test["real_time_budget_ms"] != 512):
        raise ValueError(f"请检查 {tier} 的验证清单")
    return test["cpu_onnxruntime"]["p50_ms"], test["npu_om_end_to_end"]["p50_ms"], test["npu_p95_ms"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models8", type=Path)
    parser.add_argument("models20", type=Path)
    args = parser.parse_args()
    values = [measure(args.models8, "8T"), measure(args.models20, "20T")]
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "PingFang SC") if f in fonts)
    sns.set_theme(style="whitegrid", font=font, rc={"axes.edgecolor": "#586574", "axes.linewidth": 1})
    fig, (left, right) = plt.subplots(1, 2, figsize=(143 / 25.4, 3.35), gridspec_kw={"width_ratios": [1.35, 1]})
    colors = ["#3568A4", "#C06129"]
    sns.barplot(x=["CPU", "NPU"] * 2, y=[v for row in values for v in row[:2]],
                hue=["8T", "8T", "20T", "20T"], palette=colors, saturation=1,
                errorbar=None, ax=left)
    left.set(xlabel="推理后端", ylabel="单窗口耗时 P50（ms）", ylim=(0, 3600))
    left.legend(loc="upper right", frameon=False)
    sns.barplot(x=["8T", "20T"], y=[row[2] for row in values], hue=["8T", "20T"],
                palette=colors, saturation=1, width=.55, legend=False, errorbar=None, ax=right)
    right.set(xlabel="开发板算力", ylabel="NPU 单窗口耗时 P95（ms）", ylim=(0, 620))
    right.axhline(512, color="#38424E", ls="--", lw=1.3, label="窗口时长 512 ms")
    right.legend(loc="upper right", frameon=False)
    for ax in (left, right):
        ax.grid(axis="x", visible=False)
        ax.grid(axis="y", color="#DEE4EA")
        for spine in ax.spines.values():
            spine.set_visible(True)
        for bars in ax.containers:
            if ax is right:
                ax.bar_label(bars, fmt="%.2f", padding=-19, color="white", fontsize=11)
            else:
                ax.bar_label(bars, fmt="%.2f", padding=2, fontsize=10)
    for text in fig.findobj(plt.Text):
        text.set_fontsize(10.5 * 72 / 72.27)
    fig.tight_layout()
    fig.savefig(Path(__file__).with_name("torchsig-latency.png"), dpi=200)


if __name__ == "__main__":
    main()
