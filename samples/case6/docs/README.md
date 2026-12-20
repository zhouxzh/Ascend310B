# 案例 6：智能小车

本目录是案例 6 的工程文档索引。文档按功能和阅读顺序直接编号铺在 `docs/` 下，每篇独立记录一个主题；原先按实验时间平铺的 01–46 号流水记录已合并，保留可复用的接口、参数、标定和故障结论，逐轮原始日志留在板端报告目录。

公开记录中的 `run-NNN` 为匿名实测记录编号，原始会话目录由运行程序生成。文档中的匿名目录名用于对照记录，复现时应使用本次实际生成的目录。网络示例采用文档专用地址 `192.0.2.10`、`192.0.2.20` 和占位登录账号 `board-user`，运行时替换为自己的设备地址与账号。公开版本及软件包校验信息用于复现。

运行入口和依赖见[案例 README](../README.md)；本文档面向工程复现和维护，学生教材正文见[案例 6：智能小车](../../../src/experiment/case6.md)。

## 当前入口

| 要做什么 | 先读 |
| --- | --- |
| 复现当前纯激光雷达自动建图与导航 | [07-r550-native-navigation.md](07-r550-native-navigation.md) → [08-r550-pure-lidar-mapping.md](08-r550-pure-lidar-mapping.md) |
| 接手 5 米范围、5 目标融合探索与自动返航验收 | [13-r550-fused-navigation-handoff.md](13-r550-fused-navigation-handoff.md) |
| 复现实车单分辨率建图、5 cm 与 2.5 cm 对照试验，查数据传输优化记录 | [14-r550-hybrid-3d-mapping-optimization.md](14-r550-hybrid-3d-mapping-optimization.md) |
| 查询 NPU 多传感器模型的最终转换、精度、性能、msProf 和 8T 选型 | [15-r550-npu-multisensor-model-plan.md](15-r550-npu-multisensor-model-plan.md#case6-final-npu-model-selection) |
| 查看纯雷达与融合导航的五目标返航、轨迹和资源对照 | [16-r550-lidar-rgbd-comparison.md](16-r550-lidar-rgbd-comparison.md) |
| 接车、串口、驱动协议、安全门限与标定 | [06-r550-chassis-driver.md](06-r550-chassis-driver.md) |
| 查历史道路感知实验记录 | [01-architecture.md](01-architecture.md) → [02-lane-and-scene-pipeline.md](02-lane-and-scene-pipeline.md)（历史实验，现行教程已移除） |
| 查当前车载深度相机 | [05-r550-astra-s-rgbd-camera.md](05-r550-astra-s-rgbd-camera.md) |
| 复用小车模型、传感器安装坐标与 Docker RViz2 | [12-r550-sensor-model-and-rviz.md](12-r550-sensor-model-and-rviz.md) |
| 首次创建或重装智能小车桌面 Docker 镜像 | [17-smart-car-docker-image.md](17-smart-car-docker-image.md) |
| 查最新导航策略、故障恢复和返航复测 | [18-smart-car-recovery-regression.md](18-smart-car-recovery-regression.md) |
| 三种传感器共同任务与纯深度导航验证 | [19-smart-car-three-sensor-navigation.md](19-smart-car-three-sensor-navigation.md) |
| 复现 RGB-D SLAM 定位、参考扫描与资源对照 | [21-smart-car-rgbd-slam.md](21-smart-car-rgbd-slam.md) |
| 部署 NPU 多模型、构建实物语义地图与人员动态轨迹 | [22-r550-semantic-mapping-and-dynamic-tracking.md](22-r550-semantic-mapping-and-dynamic-tracking.md) |
| 复用现有导航建图程序，对照七种神经网络的实车感知能力 | [23-r550-semantic-navigation-integration.md](23-r550-semantic-navigation-integration.md) |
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
| 05 | [R550 的 Orbbec Astra S RGB-D 深度相机](05-r550-astra-s-rgbd-camera.md) | 新板复现、ROS 2 驱动与 RGB-D 采集、DDS/RViz2 配置、网络及渲染实测 |
| 06 | [R550 差速底盘与自研驱动](06-r550-chassis-driver.md) | 硬件与串口、ROS 2 构建、驱动协议、安全状态机、标定与故障对照 |
| 07 | [R550 原生导航与自动探索](07-r550-native-navigation.md) | 正式链路、生效配置、构建运行、停止与地图保存 |
| 08 | [纯激光雷达房间建图实测与规划器能力](08-r550-pure-lidar-mapping.md) | SmacPlannerHybrid 能力、RPP/行为树/碰撞保护、本轮地图和雷达盲区 |
| 09 | [验证与限制](09-validation-and-limitations.md) | 本地与 8T 板端验证、证据分层、当前限制 |
| 10 | [测试与调试问题台账](10-troubleshooting.md) | 当前问题、已修复问题、计数口径和复测命令 |
| 11 | [发布审查：纯激光雷达导航建图](11-release-readiness.md) | 发布结论、阻断项、安全范围和最小发布清单 |
| 12 | [R550 小车模型、传感器安装与 Docker RViz2](12-r550-sensor-model-and-rviz.md) | URDF 外观、TF 安装坐标、DDS 配置、联合显示与换板复用 |
| 13 | [R550 融合自主探索、三维建图与自动返航验收](13-r550-fused-navigation-handoff.md) | 最新部署、运行步骤、异常证据和测试接手 |
| 14 | [R550 边端协同三维建图与传输优化方案](14-r550-hybrid-3d-mapping-optimization.md) | 当前板端单分辨率教学链路、5 cm 与 2.5 cm CPU/点云/带宽实测对照、历史双端实验 |
| 15 | [R550 多传感器神经网络模型选型与 Ascend 310B 移植方案](15-r550-npu-multisensor-model-plan.md) | 23 份 OM 转换与 msProf、三平台精度及性能对照、8T 最终选型、同步开销与历史证据 |
| 16 | [纯激光雷达与深度相机融合导航实车对照](16-r550-lidar-rgbd-comparison.md) | 五目标探索、返航、轨迹、地图图片、资源实测与返航优化 |
| 17 | [智能小车 Docker 镜像创建与复用](17-smart-car-docker-image.md) | 固定镜像、首次构建、复用、重装检查与旧镜像迁移 |
| 18 | [智能小车导航恢复与返航实车回归](18-smart-car-recovery-regression.md) | ROS 2 集成回归、纯雷达及融合运行、深度时效与返航策略 |
| 19 | [智能小车三种传感器自主导航对照](19-smart-car-three-sensor-navigation.md) | 统一任务、深度扫描、独立定位、回归结果 |
| 20 | [8 GB 开发板目录与运行验收](20-8gb-board-validation.md) | 旧数据迁移、模型校验、场景分类 NPU 推理与 Web 入口 |
| 21 | [智能小车 RGB-D SLAM 定位与导航对照](21-smart-car-rgbd-slam.md) | RTAB-Map 依赖安装、视觉图优化、深度有效性及独立定位对照 |
| 22 | [R550 智能小车多传感器语义建图与动态目标跟踪部署方案](22-r550-semantic-mapping-and-dynamic-tracking.md) | NPU 部署、静态实物实例、人员跟踪、语义导航与实车验收 |
| 23 | [R550 导航建图中的多模型感知对照实验](23-r550-semantic-navigation-integration.md) | 七模型切换、四组同任务实验、开源算法复用、运行开销和统一展示 |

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
├── 12-r550-sensor-model-and-rviz.md
├── 13-r550-fused-navigation-handoff.md
├── 14-r550-hybrid-3d-mapping-optimization.md
├── 15-r550-npu-multisensor-model-plan.md
├── 16-r550-lidar-rgbd-comparison.md
├── 17-smart-car-docker-image.md
├── 18-smart-car-recovery-regression.md
├── 19-smart-car-three-sensor-navigation.md
├── 20-8gb-board-validation.md
├── 21-smart-car-rgbd-slam.md
├── 22-r550-semantic-mapping-and-dynamic-tracking.md
├── 23-r550-semantic-navigation-integration.md
└── images/
    └── pure-lidar-map.png
```

## 说明与约定

- 目标硬件事实以 8T 板端实测和当前源码为准；20T 的 ROS 底盘/导航未验证，不合并结论。
- 代码工程文档使用简体中文，命令、路径、话题、日志原文和外部名称保留原样；最新发布状态以[发布审查](11-release-readiness.md)为准。
- 新增当前故障先写进唯一的问题台账；原始日志、完整哈希和机器信息留在板端报告目录，不随仓库复制，也不散落在导读文档。
