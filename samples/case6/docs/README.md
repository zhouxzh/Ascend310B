# 案例 6：智能小车

本目录记录智能小车的视觉感知、R550 底盘接入和实车验证。快速运行入口见[案例说明](../README.md)。在香橙派 AIpro 8T 上复现环境时，先读[安装与编译记录](12-aipro-8t-ros2-install-and-build.md)，再按[实施计划](10-r550-aipro-8t-migration-plan.md)和[树莓派实车记录](11-r550-raspberry-pi-5-validation.md)安排硬件复测。

| 文档 | 内容 |
| --- | --- |
| [01-architecture.md](01-architecture.md) | 组件职责、数据流和信任边界 |
| [02-lane-and-scene-pipeline.md](02-lane-and-scene-pipeline.md) | 车道线 CV 与 ResNet18 场景分类流水线 |
| [03-model-conversion-and-npu.md](03-model-conversion-and-npu.md) | PTH、ONNX、ATC、OM 和 NPU 后端 |
| [04-web-ui-and-operation.md](04-web-ui-and-operation.md) | Gradio 页面、参数、启动和停止 |
| [05-validation-and-limitations.md](05-validation-and-limitations.md) | 本地检查、板端验收和证据边界 |
| [06-troubleshooting.md](06-troubleshooting.md) | 统一测试问题台账 |
| [07-review.md](07-review.md) | 输入合同、模型证据和部署边界审查 |
| [08-r550-ros2.md](08-r550-ros2.md) | R550 差速底盘、雷达、建图与 Nav2 接入 |
| [09-r550-source-comparison.md](09-r550-source-comparison.md) | 树莓派 5 与 Atlas 源码差异、香橙派 AIpro 8T 适配清单 |
| [10-r550-aipro-8t-migration-plan.md](10-r550-aipro-8t-migration-plan.md) | 从系统盘点、串口接入到 Nav2、RRT 和视觉集成的实施顺序与验收条件 |
| [11-r550-raspberry-pi-5-validation.md](11-r550-raspberry-pi-5-validation.md) | 树莓派 5 的雷达、直行、倒车、旋转、建图与单目标探索记录 |
| [12-aipro-8t-ros2-install-and-build.md](12-aipro-8t-ros2-install-and-build.md) | 香橙派 8T 的 Humble、rosdep、Nav2、SLAM Toolbox、轮趣 11 包编译与故障排查 |
| [13-r550-aipro-8t-motion-validation.md](13-r550-aipro-8t-motion-validation.md) | 8T 接车、雷达立柱回波、RViz2 建图、直行分段测量、左转启动延迟与停车后续转 |
| [14-r550-debug-workflow.md](14-r550-debug-workflow.md) | 下一次调试从这里开始。选择记录通路，按首个停车原因排查，复盘起步延迟和停距 |
| [15-r550-calibration-baseline.md](15-r550-calibration-baseline.md) | 8T 静止重复性、地图覆盖、板端数据与动态标定缺口 |
| [16-r550-stop-response.md](16-r550-stop-response.md) | 免拆车回读轮速 PI 参数、悬空左右轮联测、虚拟串口计时和两版源码离线回放 |
| [17-r550-debug-plan.md](17-r550-debug-plan.md) | 下一轮开发任务、悬空对照试验、速度环调整条件与落地验收 |
| [18-r550-bench-validation.md](18-r550-bench-validation.md) | 独立控制程序、自动记录、四向悬空实测与停车后延迟起转 |

程序位置、职责和本地测试命令见[案例目录结构](../README.md#目录结构)。
