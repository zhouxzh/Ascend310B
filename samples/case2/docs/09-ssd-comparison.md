# SSD300 与 SSDLite320 的转换误差和推理耗时

本文记录修复前的模型。当前版本的 MobileNetV4 重新编译和验证结果见[COCO 500 张验证](10-coco500.md)，请勿把旧 OM 的耗时当作新版本数据。

[实测明细](09-ssd-metrics.csv)列出两档开发板的推理平均耗时、P50、P95、每秒推理次数、完整检测耗时、框偏移与分类分数的最大绝对误差、平均绝对误差、平均余弦相似度和模型 SHA-256。复测步骤见[模型下载与转换](04-model-download-and-conversion.md)。

## 怎样读这组数据

先看重复输入时原始输出有没有变化，再看速度。每张图片运行 4 次，把后三次分别与第一次逐元素比较，32 张图共比较 96 次。变化次数为 0 表示这批输入的重复输出一致，不能据此判断检测准确率。表中时间为毫秒，使用 `allow_fp32_to_fp16`。横线表示出现非有限值，未采用该轮计时。

| 模型 | 8T 推理 | 20T 推理 | 8T 变化次数 | 20T 变化次数 |
| :--- | ---: | ---: | ---: | ---: |
| `ssd300_resnet18` | 19.85 | 23.98 | 0 | 0 |
| `ssd300_resnet34` | 31.16 | 37.41 | 0 | 0 |
| `ssd300_resnet50` | 97.07 | 94.12 | 0 | 0 |
| `ssd300_resnet101` | 232.03 | 210.31 | 0 | 0 |
| `ssd300_resnet152` | 347.33 | 320.55 | 0 | 0 |
| `ssd320_mobilenetv1_100` | 18.16 | 14.52 | 0 | 0 |
| `ssd320_mobilenetv1_100h` | 18.28 | 13.89 | 0 | 0 |
| `ssd320_mobilenetv1_125` | 30.40 | 28.18 | 0 | 0 |
| `ssd320_mobilenetv2_050` | 12.56 | 13.40 | 0 | 0 |
| `ssd320_mobilenetv2_100` | 21.62 | 25.00 | 0 | 0 |
| `ssd320_mobilenetv2_140` | 37.27 | 39.86 | 0 | 0 |
| `ssd320_mobilenetv3_large_100` | 15.89 | 19.11 | 0 | 0 |
| `ssd320_mobilenetv3_large_150d` | 38.21 | 52.19 | 0 | 0 |
| `ssd320_mobilenetv3_small_050` | 7.87 | 7.02 | 0 | 0 |
| `ssd320_mobilenetv3_small_100` | 9.32 | 10.59 | 0 | 0 |
| `ssd320_mobilenetv4_conv_large` | 27.07 | 22.93 | 0 | 45 |
| `ssd320_mobilenetv4_conv_medium` | 12.82 | 14.70 | 0 | 72 |
| `ssd320_mobilenetv4_conv_small` | 7.33 | 7.28 | 0 | 0 |
| `ssd320_mobilenetv4_hybrid_large` | 59.47 | 59.59 | 0 | 5 |
| `ssd320_mobilenetv4_hybrid_medium` | 20.48 | — | 3 | 69 |

## 重复推理暴露的问题

5 款 ResNet 的重复输出在两板上都一致。20T 上 MobileNetV4 Conv Large 和 Conv Medium 的重复输出有变化，首次测试分类分数最大绝对误差分别约为 10.56 和 12.06。即使平均余弦相似度很高，个别输出也可能偏差很大。

20T 的 Hybrid Large 在首轮对照中生成了完整记录，但复测时 96 次中有 3 次输出包含非有限值。Hybrid Medium 在 20T 上有 17 次，在 8T 上有 3 次输出变化但未观察到非有限值。不要用有非有限值的输出做选型。复核其他模型时可替换下面的文件名。

```bash
python scripts/check_ssd_repeat.py --om compare-models/ssd320_mobilenetv4_hybrid_medium.om
```

两板另以 `must_keep_origin_dtype` 转换 Hybrid Medium。8T、20T 的平均推理时间分别是 42.70 ms、32.47 ms。该轮重复比较中 8T 的变化次数为 0，20T 为 4，均未记录到非有限值。仅改变精度设置还不能解释 20T 的输出变化。

## 输入与计时

- 使用[固定版 20 个 ONNX](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/208ac1936cb8f2b7673faee91385c5d4b9647f53/case2/onnx)和[COCO 课堂子集](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/6840406c3a56a0e4a9fea06a326fbaa82c2a9cd5/case2)。两板的 32 个 JPEG 摘要逐张一致。选图时排除了带 person 标注的图片，不能将本次结果当作完整 COCO mAP 或行人跟踪指标。
- CANN 8.0.0、驱动 25.2.0、Python 3.9.25。8T 用 Ascend310B4，20T 用 Ascend310B1。两板均显示 Alarm，记录到 80E3A203 和 80F18003，尚无证据确认告警与输出变化的因果关系。8T 的两款 Hybrid 初次编译退出码为 255，降低编译并发后均生成 OM。
- ATC 输入为 NCHW、batch 1，SSD300 使用 300×300，SSDLite320 使用 320×320。先完成转换，再顺序测量。每个模型预热 10 次，推理测 3 轮，每轮 32 张，计时包括输入输出拷贝和同步执行。FPS 取 1000 除以平均毫秒数。分位数使用 NumPy 默认线性插值。检测另测 32 张，含预处理、推理与解码，置信度阈值 0.5，NMS 阈值 0.45，最多保留 100 框。
- ONNX Runtime 单线程 CPU 参照与 OM 使用同一预处理结果。每张图分别比较两路原始张量，在 32 张上汇总误差。测速脚本 SHA-256 为 `a18cdae77864ca8b8c80e37d555a27a01094dcdaef883010471f3ab90c04f03d`。运行采用板上已有的 Case2 后端和本次工作目录脚本，未验证从公开 Git 提交全新部署。
- 各板证据位于 `/home/HwHiAiUser/Documents/Ascend310/workspaces/case2/ssd20-<tier>-208ac19/reports/`，档位取 `8t` 或 `20t`。查看 `timing/`、`keep/`、`rep-all.log`、`nonfinite.log` 和 `system.txt`。
