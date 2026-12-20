"""从 Case7 的 COCO-CN 报告摘录统计量，重绘教材插图。"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

# samples/case7/reports/{datasets,benchmarks}/
# coco_cn_case7_{retrieval,performance}_20260827_{board,newboard}.json
# 两次计时的 before.npu.output 均为 310B4。仓库不分发原始报告。
runs = {
  "board": {
    "soc": "310B4",
    "metrics": {
      "en": {
        "recall_at_1": 0.9,
        "recall_at_3": 1,
        "recall_at_5": 1
      },
      "zh": {
        "recall_at_1": 0.8,
        "recall_at_3": 0.95,
        "recall_at_5": 1
      }
    },
    "ms": {
      "image_encode:mobileclip_s0": [
        55.89782100014418,
        56.10634630024833
      ],
      "image_encode:chinese_clip_rn50": [
        39.61127599995962,
        39.86804039996059
      ],
      "image_encode:resnet50_feature": [
        31.46773349999421,
        31.600088599748233
      ],
      "text_encode:mobileclip_s0": [
        12.567684499799725,
        12.663369749839148
      ],
      "text_encode:chinese_clip_rn50": [
        11.988268000095559,
        12.048003649738348
      ],
      "faiss_search:mobileclip_s0": [
        0.4128409998429561,
        0.44855009989532846
      ],
      "similar_image:mobileclip_s0": [
        58.025394999958735,
        58.26487060007821
      ],
      "api_text:auto_en": [
        18.447976499828656,
        19.56289800004925
      ],
      "api_text:auto_zh": [
        18.01118700018378,
        18.41705384999841
      ]
    }
  },
  "newboard": {
    "soc": "310B4",
    "metrics": {
      "en": {
        "recall_at_1": 0.9,
        "recall_at_3": 1,
        "recall_at_5": 1
      },
      "zh": {
        "recall_at_1": 0.8,
        "recall_at_3": 0.95,
        "recall_at_5": 1
      }
    },
    "ms": {
      "image_encode:mobileclip_s0": [
        55.45218949964692,
        55.66185830016366
      ],
      "image_encode:chinese_clip_rn50": [
        39.53516199999285,
        39.7260700003244
      ],
      "image_encode:resnet50_feature": [
        31.499006500325777,
        31.644322050351548
      ],
      "text_encode:mobileclip_s0": [
        12.556069999845931,
        12.65885584971329
      ],
      "text_encode:chinese_clip_rn50": [
        12.023956500343047,
        12.086629749728672
      ],
      "faiss_search:mobileclip_s0": [
        0.4294974996810197,
        0.44684234931082756
      ],
      "similar_image:mobileclip_s0": [
        56.53269699996599,
        56.90364194983886
      ],
      "api_text:auto_en": [
        19.53644549985256,
        20.029986550071044
      ],
      "api_text:auto_zh": [
        19.084010500137083,
        19.59876979967703
      ]
    }
  }
}
out = Path(__file__).parent
sns.set_theme(style="whitegrid", font="Microsoft YaHei", rc={
    "axes.edgecolor": "#536270", "axes.linewidth": 0.9,
    "axes.spines.top": True, "axes.spines.right": True,
})
colors = ["#366B98", "#C85A27"]
PRINT_FONT = 10.5 * 72 / 72.27


def save(fig, name):
    for text in fig.findobj(plt.Text):
        text.set_fontsize(PRINT_FONT)
    fig.tight_layout(pad=0.65)
    fig.savefig(out / f"album-{name}.png", dpi=180)
    plt.close(fig)


assert runs["board"]["metrics"] == runs["newboard"]["metrics"]
fig, ax = plt.subplots(figsize=(143 / 25.4, 3.0))
for i, lang in enumerate(["zh", "en"]):
    metrics = runs["board"]["metrics"][lang]
    bars = ax.bar(np.arange(3) + (i - .5) * .34,
                  [metrics[f"recall_at_{k}"] * 100 for k in (1, 3, 5)],
                  width=.33, color=colors[i], label=["中文", "英文"][i])
    ax.bar_label(bars, fmt="%.0f", padding=2)
ax.set(xticks=range(3), xticklabels=["1", "3", "5"], ylim=(0, 115),
       xlabel="返回照片数 K", ylabel="查询命中率（%）")
ax.grid(axis="x", visible=False)
ax.legend(loc="lower center", ncol=2, framealpha=1)
save(fig, "recall")

keys = list(runs["board"]["ms"])
labels = ["MobileCLIP 图像", "Chinese-CLIP 图像", "ResNet50 图像",
          "MobileCLIP 文本", "Chinese-CLIP 文本", "FAISS 检索",
          "以图搜图", "英文搜索接口", "中文搜索接口"]
# reports/native-timing.json，三张练习图，首张为红黄图。
# 8T 和 20T 分别加载 310B4 和 310B1 原生 OM。每组数值为 P50、P95（ms）。
classroom = {
    "8t": {
        "soc": "310B4",
        "ms": {
            "image_encode:mobileclip_s0": [
                34.5724,
                34.8884
            ],
            "image_encode:chinese_clip_rn50": [
                39.8541,
                40.0272
            ],
            "image_encode:resnet50_feature": [
                32.0197,
                32.1675
            ],
            "text_encode:mobileclip_s0": [
                12.5781,
                12.662
            ],
            "text_encode:chinese_clip_rn50": [
                12.0051,
                12.0691
            ],
            "faiss_search:mobileclip_s0": [
                0.1993,
                0.2152
            ],
            "similar_image:mobileclip_s0": [
                34.7036,
                35.3924
            ],
            "api_text:auto_en": [
                18.4176,
                18.8245
            ],
            "api_text:auto_zh": [
                17.6779,
                18.1228
            ]
        }
    },
    "20t": {
        "soc": "310B1",
        "ms": {
            "image_encode:mobileclip_s0": [
                35.8247,
                37.5345
            ],
            "image_encode:chinese_clip_rn50": [
                40.9789,
                42.1299
            ],
            "image_encode:resnet50_feature": [
                33.3533,
                34.2385
            ],
            "text_encode:mobileclip_s0": [
                9.2235,
                9.5348
            ],
            "text_encode:chinese_clip_rn50": [
                8.0181,
                8.1233
            ],
            "faiss_search:mobileclip_s0": [
                0.204,
                0.3093
            ],
            "similar_image:mobileclip_s0": [
                36.1719,
                38.1906
            ],
            "api_text:auto_en": [
                15.8325,
                16.5381
            ],
            "api_text:auto_zh": [
                14.4157,
                14.9071
            ]
        }
    }
}


def timings(data, start, end, series, filename):
    fig, ax = plt.subplots(figsize=(143 / 25.4, 3.6))
    selected = keys[start:end]
    pos = np.arange(len(selected))
    for i, (run, j, legend) in enumerate(series):
        values = [data[run]["ms"][key][j] for key in selected]
        ax.scatter(values, pos + (i - (len(series)-1)/2) * .18,
                   marker=["o", "s", "^", "D"][i], color=colors[i % 2],
                   label=legend)
    ax.set(yticks=pos, yticklabels=labels[start:end], xlim=(-0.8, None),
           ylabel="计时项目", xlabel="耗时（ms）")
    ax.invert_yaxis()
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1), ncol=2,
              frameon=False, fontsize=PRINT_FONT)
    save(fig, filename)


for j, name in enumerate(["P50", "P95"]):
    timings(runs, 0, 5, [(k, j, f"8T 第{i+1}次 {name}") for i, k in enumerate(runs)],
            name.lower())
for data, prefix, names in [(runs, "history", ["8T 第1次", "8T 第2次"]),
                            (classroom, "class", ["8T", "20T"])]:
    series = [(k, j, names[i] + " " + m) for j, m in enumerate(["P50", "P95"])
              for i, k in enumerate(data)]
    timings(data, 5, 9, series, prefix+"-service")
    if data is classroom:
        timings(data, 0, 5, series, prefix+"-model")
