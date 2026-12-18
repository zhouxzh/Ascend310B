# 案例 6：智能小车

本目录是案例 6 的工程文档索引。文档按功能和阅读顺序直接编号铺在 `docs/` 下，每篇独立记录一个主题；原先按实验时间平铺的 01–46 号流水记录已合并，保留可复用的接口、参数、标定和故障结论，逐轮原始日志留在板端报告目录。

运行入口和依赖见[案例 README](../README.md)；本文档面向工程复现和维护，学生教材正文见[案例 6：智能小车](../../../src/experiment/case6.md)。

## 当前入口

| 要做什么 | 先读 |
| --- | --- |
| 复现当前纯激光雷达自动建图与导航 | [07-r550-native-navigation.md](07-r550-native-navigation.md) → [08-r550-pure-lidar-mapping.md](08-r550-pure-lidar-mapping.md) |
| 接车、串口、驱动协议、安全门限与标定 | [06-r550-chassis-driver.md](06-r550-chassis-driver.md) |
| 复现视觉感知、模型转换和 Gradio 页面 | [01-architecture.md](01-architecture.md) → [02-lane-and-scene-pipeline.md](02-lane-and-scene-pipeline.md) |
| 查当前车载深度相机 | [05-r550-astra-s-rgbd-camera.md](05-r550-astra-s-rgbd-camera.md) |
| 查验证结论、已知限制和发布前缺口 | [09-validation-and-limitations.md](09-validation-and-limitations.md) → [11-release-readiness.md](11-release-readiness.md) |
| 查故障根因、修复和回归状态 | [10-troubleshooting.md](10-troubleshooting.md) |
| 运行或维护测试 | [tests/README.md](../tests/README.md) |

## 文档一览

| 编号 | 文档 | 内容 |
| --- | --- | --- |
| 01 | [系统架构](01-architecture.md) | 视觉感知、NPU/CPU 后端与页面入口的整体关系 |
| 02 | [车道线与场景分类流水线](02-lane-and-scene-pipeline.md) | OpenCV 车道线、ResNet18 场景分类与输入输出 |
| 03 | [模型转换与 NPU 后端](03-model-conversion-and-npu.md) | ONNX/OM、ATC、后端选择和回退边界 |
| 04 | [Web 页面与运行操作](04-web-ui-and-operation.md) | Gradio 页面、启动、上传与结果读取 |
| 05 | [R550 的 Orbbec Astra S RGB-D 深度相机](05-r550-astra-s-rgbd-camera.md) | 车载相机识别、厂家标称规格、接口形态与未验证边界 |
| 06 | [R550 差速底盘与自研驱动](06-r550-chassis-driver.md) | 硬件与串口、ROS 2 构建、驱动协议、安全状态机、标定与故障对照 |
| 07 | [R550 原生导航与自动探索](07-r550-native-navigation.md) | 正式链路、生效配置、构建运行、停止与地图保存 |
| 08 | [纯激光雷达房间建图实测与规划器能力](08-r550-pure-lidar-mapping.md) | SmacPlannerHybrid 能力、RPP/行为树/碰撞保护、本轮地图和雷达盲区 |
| 09 | [验证与限制](09-validation-and-limitations.md) | 本地与 8T 板端验证、证据分层、当前限制 |
| 10 | [测试与调试问题台账](10-troubleshooting.md) | 当前问题、已修复问题、计数口径和复测命令 |
| 11 | [发布审查：纯激光雷达导航建图](11-release-readiness.md) | 发布结论、阻断项、安全范围和最小发布清单 |

## 目录结构

```text
samples/case6/docs/
├── README.md
├── 01-architecture.md
├── 02-lane-and-scene-pipeline.md
├── 03-model-conversion-and-npu.md
├── 04-web-ui-and-operation.md
├── 05-r550-astra-s-rgbd-camera.md
├── 06-r550-chassis-driver.md
├── 07-r550-native-navigation.md
├── 08-r550-pure-lidar-mapping.md
├── 09-validation-and-limitations.md
├── 10-troubleshooting.md
├── 11-release-readiness.md
└── images/
    └── pure-lidar-map.png
```

## 说明与约定

- 目标硬件事实以 8T 板端实测和当前源码为准；20T 的 ROS 底盘/导航未验证，不合并结论。
- 代码工程文档使用简体中文，命令、路径、话题、日志原文和外部名称保留原样；最新发布状态以[发布审查](11-release-readiness.md)为准。
- 新增当前故障先写进唯一的问题台账；原始日志、完整哈希和机器信息留在板端报告目录，不随仓库复制，也不散落在导读文档。
