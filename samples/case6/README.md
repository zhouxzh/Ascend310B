# 案例 6：智能小车

使用昇腾 310B、ROS 2 Humble、Nav2 和 RViz2 完成 R550 室内移动机器人的定位、二维与三维建图、自主探索及返航。NPU 模型作为可选语义感知模块。

## 环境与硬件准备

按[底盘驱动](docs/06-r550-chassis-driver.md)、[导航环境](docs/07-r550-native-navigation.md)和[深度相机](docs/05-r550-astra-s-rgbd-camera.md)准备 ARM64 ROS 2 Humble、R550、M10P 激光雷达及 Astra S，并完成驱动与探索包的构建。

```bash
cd ~/Ascend310B/samples/case6
bash setup.sh
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
```

## 课堂数据

当前导航实验使用实时 ROS 2 传感器数据。需要历史道路感知练习包时，在案例目录运行 `python scripts/download_datasets.py` 从[教材数据集仓库](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main/case6)获取 `lane-demo`，再运行 `python scripts/download_datasets.py --check` 离线校验。模型评测数据来源及实验协议见[多传感器模型工程记录](docs/15-r550-npu-multisensor-model-plan.md)。

## 启动导航与 RViz2

先运行静止检查。需要在封闭场地现场监护、可以立即切断驱动时，才使用 `--supervised`。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --check-seconds 90
```

电脑端在案例目录执行（替换示例账号与 IP），Docker RViz2 镜像准备见[显示环境](docs/17-smart-car-docker-image.md)。

```bash
bash ros2/rviz/run_live.sh board-user@192.0.2.10
```

融合导航使用 `--sensor fusion --localization wheel-imu --depth-memory`；纯深度导航使用 `--sensor depth --localization rtabmap`，先按[RGB-D SLAM 文档](docs/21-smart-car-rgbd-slam.md)准备 RTAB-Map。正常停止使用 `python -B ros2/src/ascend_r550_navigation/native_room.py --stop`。

## 两米快速建图与返航

完成静止检查、模型准备和下文的网格镜像构建后，从两端的案例目录操作。电脑先开启 RViz2，默认创建带时间戳的独立输出目录。

```bash
bash ros2/rviz/run_live.sh --quick-2m --profile esanet board-user@192.0.2.10
```

快速界面默认采用 2 cm TSDF 体素。复现 1 cm 实测记录可在上述命令前设置 `CASE6_MESH_RESOLUTION=.01`，需要更细的网格时也可设置 `.015`。相机采集保持 640×480。

板端停车并朝向客厅，确认身后有可供拟合的直墙。首次只采集一次原点，使用新的实验目录。

```bash
demo=ros2/src/ascend_r550_navigation/semantic_mobile_compare.sh
run=docs/evidence/8T/driver/nav/quick2m-new
bash "$demo" --capture-origin "$run"
```

拔掉充电线、清空路线、安排现场监护且可以立即切断驱动后，再运行移动命令。小车在后墙前 3 m 和起点半径 2 m 的交集内选取两个观测点，结束后自动返航。

```bash
bash "$demo" --quick-2m --supervised "$run" esanet
```

快速模式默认几何请求 0.75 Hz、模型请求 0.125 Hz，电脑端以 2 cm 体素和 3 s 网格刷新间隔显示。`--fusion` 可启用激光与实测 RGB-D 融合导航及人员语义限速，使用相同的共同原点与返航入口。当前优化版本应先完成禁运动检查。

切换模型时关闭旧界面，电脑和板端同步替换模型名，保留同一原点目录。通过独立雷达原点检查后才能开始下一轮。需要提前返航时，在另一个已激活环境的板端终端执行 `python -B ros2/src/ascend_r550_navigation/native_room.py --return-home`。需要停止任务时使用 `--stop`，现场紧急情况直接切断驱动。测试边界见[发布审查](docs/11-release-readiness.md)。

## 按需启用 NPU 感知

从[教材公开模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6) 获取模型，下载文件清单由 `models/manifest.json` 管理。下载器默认使用 `hf-mirror.com`，逐文件验证字节数和 SHA-256。镜像未同步时可执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。

以下导航感知实验使用 8T OM。校验选定模型后，在导航命令中增加相应 `--semantic-model`。RGB-D 模型可使用融合、深度或带 `--perception-rgbd` 的激光雷达导航模式，人员检测模型要求雷达或融合模式。

```bash
python scripts/download_models.py --list
python scripts/download_models.py --model emsanet --tier 8T
python scripts/download_models.py --model emsanet --tier 8T --check
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory \
  --depth-width 320 --semantic-model emsanet --rgb-preview --check-seconds 90
```

准备 FDCT 深度补全模型时，可通过 `python scripts/download_models.py --model fdct --tier 8T` 单独下载，再将运行参数中的模型名改为 `fdct`。

下载器也支持 `--tier 20T` 获取 20T 运行模型、`--onnx` 获取 ONNX、`--all` 获取清单中的全部产物。`--list` 仅列出文件，`--check` 仅离线校验。

电脑端使用 `bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10`。更多模型及静态联合感知记录见[语义地图](docs/22-r550-semantic-mapping-and-dynamic-tracking.md)和[导航集成](docs/23-r550-semantic-navigation-integration.md)。

完成模型校验后，可停车依次比较八种模型。每种模型采样 60 秒并生成 `comparison.csv`，实验过程不启动底盘驱动。

```bash
python scripts/download_models.py --tier 8T
python scripts/download_models.py --tier 8T --check
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/semantic-compare-001 60
```

在现场监护下进行累计三维地图实验时，使用 `--perception-3d` 将 Astra S 点云送入独立 OctoMap，并将模型输出累计到地图坐标系。下列命令使用纯雷达导航并完成两个探索目标后返航。运行前确认小车已放回标记原点、路线畅通。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --perception-rgbd --perception-3d --rgb-preview \
  --localization wheel-imu --depth-width 320 \
  --octomap-resolution 0.05 --octomap-hz 0.25 \
  --semantic-model esanet --semantic-hz 0.25 \
  --explore-radius 2.5 --max-explore-goals 2 --supervised
```

更换 `--semantic-model` 可选择 `esanet`、`emsanet`、`dfnet`、`drow3`、`dr-spaam`、`pointnet` 或 `pointnet2`。每轮结束后重新启动 RViz2，避免保留上一轮显示的地图与识别结果。查看[移动与三维实测记录](docs/23-r550-semantic-navigation-integration.md)了解对照参数和输出文件。

若需要实际 RGB-D 彩色三角网格，在电脑 WSL 中构建一次桌面网格镜像，再打开 RViz2。小车停车时可使用传感器静态模式，底盘驱动无需启动。

```bash
docker build -f ros2/rviz/Dockerfile.mesh -t smart-car:humble-mesh ros2/rviz
bash ros2/rviz/run_live.sh --semantic-static --mesh --rgb-preview board-user@192.0.2.10
```

实车完成复位并进入有人监护的三维导航会话后，电脑端使用 `--semantic --mesh --rgb-preview` 观察增量网格。`Model fused mesh` 默认显示模型感知与实测三角网格的融合结果。选中 `TSDF color mesh` 或 `Semantic class mesh` 前先关闭 `Model fused mesh`，以避免重叠显示。`Model instance labels`、`Observed camera path`、`Navigation plan` 可单独开关。左侧 `Mesh status and legend` 只显示必要状态、类别图例和一张预览图，优先显示模型预览，尚无模型输出时显示实时 RGB。桌面端按模型保存完整网格及语义/实例标签至 `outputs/mesh/`，切换模型时自动重置当前融合地图。停车时适合观察相机当前可见的表面，停止接收关键帧后保留网格并提示暂停状态。

按任务选择 RViz2 配置，减少板端转发话题及桌面显示项。纯雷达导航使用 `--profile lidar`，RGB-D 几何建图使用 `--profile rgbd`；语义三维网格使用 `--mesh --rgb-preview --profile emsanet`，其中模型名可替换为八种已集成模型之一。多模型连续对照使用 `--profile auto`。模型配置须与板端当前推理模型一致。网格默认最多显示 16000 个三角面，完整 PLY 保持 1.5 cm TSDF 重建分辨率。显示帧率为 12 FPS，模型预览画面叠加当前帧主要类别。

## 目录与测试

- `ros2/`：驱动、导航配置、建图与 RViz2。
- `chassis/`：底盘接口、标定与协议。
- `vision/`：PyACL 感知模型、前后处理和基准实验。
- `diagnostics/`：离线诊断和采集分析。
- `models/`：按算力档位组织的模型。
- `tests/`：离线测试与手工硬件集成脚本。
- `docs/`：[工程文档和实测记录](docs/README.md)。

```bash
python -B -m pytest -q tests
```

实车实验前请查看[测试说明](tests/README.md)及[验证与限制](docs/09-validation-and-limitations.md)。
