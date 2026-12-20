# case8 工程文档

case8 是教材中的一个实践案例：在 Ascend 310B 上使用 YOLOv10 和 HaGRID
完成实时手势检测，再通过 WebRTC 将带检测框的视频发送到浏览器。

学习目标包括 HaGRID 目标检测、ONNX 校验与 ATC 转换、PyACL 摄像头推理、CANN VENC 或显式选择的 CPU H.264 编码，以及 WebRTC 实时视频传输。

## 📚 推荐阅读顺序

| 文档 | 内容 |
| --- | --- |
| [01 项目设计](01-project-design.md) | 任务理论、系统设计和数据流 |
| [02 程序解析](02-program-analysis.md) | 源码模块、接口、生命周期和错误处理 |
| [03 模型、数据集与转换](03-model-dataset-and-conversion.md) | HaGRID、模型输入和输出格式、ONNX、ATC 和 OM |
| [04 部署与测试](04-deployment-and-testing.md) | 板端环境、部署命令和验收方法 |
| [05 问题与版本兼容性](05-known-issues-and-version-compatibility.md) | CANN VENC 实测结果和已知限制 |
| [测试问题台账](06-troubleshooting.md) | 统一登记 VENC/IOMMU 故障、证据和回归边界 |
| [案例审查报告](07-review.md) | NMS、任务术语、性能证据和发布边界审查 |
| [双板模型复核](08-native-model-checks.md) | 四个模型的原生推理、标签、NMS对照及无实拍界面 |
| [HaGRIDv2测试子集与三种NMS策略](10-hagrid-nms.md) | 官方测试集固定抽样、双板四模型精度与后处理比较 |
| [石头剪刀布泛化实验](09-gesture-accuracy.md) | 跨数据集标签映射、双板计分和示例图来源 |
| [模型权重来源与校验](11-weight-provenance.md) | 原作者权重、SHA-256、导出方法和许可 |
| [8 GB 开发板目录、数据与运行验收](12-8gb-board-validation.md) | 上游下载中断、离线缓存复核、WebRTC 入口和 PyACL 推理 |

## 🔗 代码入口

- 服务端：[`scripts/webrtc_om_app.py`](../scripts/webrtc_om_app.py)
- NPU 推理：[`hagrid_yolo/`](../hagrid_yolo/)
- CANN VENC、DVPP 和 V4L2：[`webrtc_app/`](../webrtc_app/)
- 浏览器前端：[`web/`](../web/)
- ONNX 导出：[`scripts/export_yolo_to_onnx.py`](../scripts/export_yolo_to_onnx.py)
- ONNX 到 OM：[`scripts/atc_convert.sh`](../scripts/atc_convert.sh)

## 🧭 文档边界

`samples/case8/README.md` 只负责快速部署和启动；`src/experiment/case8.md`
负责教材叙述；本目录负责工程设计、源码解析、模型转换、板端操作和实测
证据。模型权重、ONNX、OM、数据集和运行报告不属于 Git 中的文档资产。

文档中的结论使用以下标签：

- `observed-pass`：指定软硬件组合下实际通过。
- `observed-fail`：指定软硬件组合下实际失败。
- `documented`：来自供应商资料或项目输入资料。
- `inferred`：由多个观测推断，尚未独立确认。
- `untested`：尚未执行，不能写成支持或修复。

后续只需更新对应主题的文档：设计改 `01`，源码改 `02`，模型改 `03`，
部署和测试改 `04`，新故障或新环境改 `05`。

实测记录包含板卡、系统日期、驱动、固件、CANN、模型和命令。CPU 编码与硬件编码分别验收；CANN VENC 失败时保持明确失败状态。
