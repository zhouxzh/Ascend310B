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

## 按需启用 NPU 感知

准备教师授权的 8T 模型，检查选定模型后，在导航命令中增加相应 `--semantic-model`。RGB-D 模型可使用融合、深度或带 `--perception-rgbd` 的激光雷达导航模式，人员检测模型要求雷达或融合模式。

```bash
python scripts/download_models.py --list
python scripts/download_models.py --model emsanet --check
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory \
  --depth-width 320 --semantic-model emsanet --rgb-preview --check-seconds 90
```

电脑端使用 `bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10`。更多模型及静态联合感知记录见[语义地图](docs/22-r550-semantic-mapping-and-dynamic-tracking.md)和[导航集成](docs/23-r550-semantic-navigation-integration.md)。

完成模型校验后，可停车依次比较七种模型。每种模型采样 60 秒并生成 `comparison.csv`，实验过程不启动底盘驱动。

```bash
python scripts/download_models.py --check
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
