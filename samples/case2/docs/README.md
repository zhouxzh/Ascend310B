# Case 2 文档索引

本目录记录目标检测与跟踪案例的代码契约、模型转换、运行方式、证据边界和问题台账。快速运行入口见 `samples/case2/README.md`，教材正文见 `src/experiment/case2.md`。

| 文档 | 内容 |
| --- | --- |
| [01-architecture.md](01-architecture.md) | 检测/跟踪组件、数据流和边界 |
| [02-detection-pipeline.md](02-detection-pipeline.md) | SSD 预处理、backend、解码、NMS 和绘制 |
| [03-tracking-pipeline.md](03-tracking-pipeline.md) | IoU+Kalman 轻量跟踪、轨迹生命周期和参数 |
| [04-model-download-and-conversion.md](04-model-download-and-conversion.md) | Hugging Face 下载、ONNX、ATC 和 SoC |
| [05-runtime-and-operation.md](05-runtime-and-operation.md) | 摄像头/视频、显示、保存和计时 |
| [06-validation-and-troubleshooting.md](06-validation-and-troubleshooting.md) | 验证边界和统一问题台账 |
| [07-review.md](07-review.md) | 模型资产、接口和证据边界审查 |
| [08-web-deployment-and-board-acceptance.md](08-web-deployment-and-board-acceptance.md) | 网页使用、固定版本部署与三块板的实测记录 |

当前发布版见 [MobileNetV4 重复推理与 COCO 500 张验证](10-coco500.md)和[双板精度数据](10-coco500.csv)。修复前的转换误差与推理耗时见[早期对照](09-ssd-comparison.md)和[逐模型数据](09-ssd-metrics.csv)。

[20 款 SSD 检测模型的推理耗时与算子分布](11-msprof.md)提供 8T 和 20T 的逐模型计时、文件大小、算子明细与复测命令。

[8 GB 开发板目录与运行验收](12-8gb-board-validation.md)记录新板资源校验、合成视频跟踪和测试结果。

## 代码入口

```text
scripts/detection_app.py          检测
scripts/tracking_app.py           检测 + 跟踪
scripts/tracking_web.py           局域网实时跟踪预览
scripts/download_models.py        模型下载
scripts/convert_onnx_to_om.py     ONNX → OM
ssdlite/                          backend、decoder、预处理/后处理
tracking/                         Kalman 与轻量跟踪器
utils/                            OpenCV 运行时、输入和绘制
```
