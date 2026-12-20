# 案例 6：智能小车

基于昇腾 310B 的智能小车视觉感知系统，结合**经典 CV 车道线检测**与
**ResNet18 驾驶场景分类**，为自动驾驶提供道路理解能力。

## 接入轮趣 R550 差速底盘

当前有人监护的纯激光雷达导航与建图入口是 [R550 原生导航与自动探索](docs/07-r550-native-navigation.md)；实测地图、规划器能力和边界见[纯激光雷达房间建图实测](docs/08-r550-pure-lidar-mapping.md)。硬件/串口、自研驱动、固定 Atlas 雷达工作空间、标定与安全门限集中在[R550 差速底盘与自研驱动](docs/06-r550-chassis-driver.md)。能否发布与已知缺口见[发布审查](docs/11-release-readiness.md)。

原生导航的链路是 `native_room.py → Nav2/行为树 → 速度平滑 → 碰撞监控 → 自研驱动`；视觉页面和 Gradio 不在这条速度链上。不要与原厂驱动或其它进程同时占用底盘串口。默认只读检查，`--supervised` 才会使能电机，必须在封闭场地、有人监护并能立即切断驱动的条件下使用。

自研驱动位于 `ros2/src/ascend_r550_driver/`，导航配置与固定版本 explore_lite 补丁位于 `ros2/src/ascend_r550_navigation/`。开发机可用 Docker 复现协议/PTY 测试：`wsl.exe -d Ubuntu -- bash samples/case6/scripts/test_r550_docker.sh`；板端构建按底盘文档执行 `build_room_driver.sh` 与 `build_room_explorer.sh`。旧的 trial/lite_room/tracking 分段入口不再作为当前导航方式。

## 下载并核对板端模型

在 `~/Ascend310B/samples/case6` 激活 `ascend` 并加载 CANN。脚本根据本板算力下载[固定版本](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case6)，默认选择运行所需的文件。另需 ONNX 时执行 `python scripts/download_models.py --onnx`。

```bash
python scripts/download_models.py
python scripts/download_models.py --check
```

镜像未同步时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。`--check` 按 `models/manifest.json` 离线校验大小和 SHA-256。

## 项目说明

本项目演示**经典 CV + 深度学习**的混合感知工作流：

| 阶段 | 位置 | 操作 |
| :--- | :--- | :--- |
| 1 | 工作站 / 昇腾设备 | 导出 ResNet18 场景分类模型 (ONNX → OM) |
| 2 | 昇腾 310B NPU / CPU | 驾驶场景分类推理 |
| 3 | CPU | 经典 CV 车道线检测 (OpenCV) |
| 4 | 浏览器 | Gradio Web 界面展示感知结果 |

## 目录结构

```text
case6/
├── app.py                 # Gradio Web 界面入口
├── vision/                 # 图像处理与推理
│   ├── lane_detector.py    # OpenCV 车道线检测
│   └── scene_classifier.py # ResNet18 场景分类
├── chassis/                # 连接底盘及启动 ROS 2
│   ├── r550.py             # 源码准备、冷启动预检、建图和导航
│   └── r550_bench.py       # 单次悬空控制与自动记录，默认伪终端
├── ros2/                   # 自研 ROS 2 底盘驱动工作空间
├── diagnostics/            # 观测和离线分析，不发运动指令
│   ├── r550_trace.py       # 话题记录、单段动作和伪终端复盘
│   ├── r550_pi_read.py     # 蓝牙回读、双通路记录和文件分析
│   └── r550_pi_replay.py   # 原厂速度环函数离线回放
├── tests/                  # 离线 pytest；hardware/ 为手动 ROS 驱动集成脚本
├── docs/                   # 按功能分组的工程文档、问题台账和证据
├── config.py               # 配置常量
├── prepare_models.py       # ONNX 导出 & OM 转换
├── setup.sh                # 一键环境安装
├── requirements.txt        # Python 依赖
├── data/                   # 运行时数据目录
├── models/                 # 模型文件目录
└── README.md
```

新增运动控制和串口写入逻辑放入 `chassis/`，不得混入视觉页面或诊断采集器。离线测试集中在 `tests/`，硬件集成脚本放 `tests/hardware/`。开发机临时文件放仓库根目录 `tmp/` 下的任务子目录。板端原始记录留在对应工作空间的 `docs/evidence/`，不放入源码目录。

在本目录执行离线检查，预检模块需要 PyYAML。

```bash
python3 -B -m pytest -q tests
python3 -B diagnostics/r550_trace.py --demo
# Linux 或 WSL，默认仅写伪终端
python3 -B -m chassis.r550_bench right
python3 -B -m chassis.r550_bench forward --simulate-loss
```

测试结构、C++ 选点测试和手工硬件脚本见 [tests/README.md](tests/README.md)。从案例目录用 `-m` 启动独立控制程序。本地模拟报告写入仓库 `tmp/case6-bench/`。

## 快速开始

### 环境安装

```bash
# 8T
bash setup.sh --soc-version Ascend310B4

# 20T
bash setup.sh --soc-version Ascend310B1
```

`setup.sh` 只使用已有的 conda `ascend` Python 3.9 环境，并设置
`PYTHONNOUSERSITE=1`；它不执行 `sudo apt`、不回退 base，也不使用
`pip --user`。系统级 OpenCV/PortAudio 等依赖由操作者按开发板镜像预先安装。

### 准备模型

setup.sh 已自动执行此步骤。如需手动重做：

```bash
# ONNX 导出 (可在开发机上运行)
python3 prepare_models.py --onnx-only

# ONNX → OM 转换 (需在昇腾设备上运行)
python3 prepare_models.py --soc-version Ascend310B1  # 20T；8T 使用 Ascend310B4
```

脚本在 8T 上默认设置 `TE_PARALLEL_COMPILER=1`，避免 ATC 并行编译子进程
耗尽内存后触发 OOM killer。需要提高并行度时，应由操作者显式覆盖该环境变量。

### 启动服务

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python app.py
```

从开发电脑运行 `ssh -N -L 7860:127.0.0.1:7860 HwHiAiUser@<开发板IP>` 后访问 `http://127.0.0.1:7860`，上传道路图像查看车道线和场景分类结果。在开发板本机可用 `http://127.0.0.1:7860`。

### 命令行选项

```bash
python3 app.py --port 8080        # 指定端口
python3 app.py --share            # 需先设置 CASE6_PASSWORD，账号为 case6
```

## 运行模式

### NPU 模式

只有在 `models/om/<算力>/resnet18_scene.om` 存在、`import acl` 成功且 ACL/OM 初始化通过时，场景分类才使用 NPU。任何一步失败都会回退 CPU；页面“系统信息”会显示实际后端。

### CPU 回退

没有可用的 Ascend 运行时或 OM 时自动回退到 PyTorch ResNet18。若没有经过训练的 PTH，当前脚本会使用 ImageNet backbone 加随机初始化的 5 类 head，分类结果没有质量意义。车道线检测始终在 CPU 上运行（纯 OpenCV）。

## 工程文档

完整的架构、流水线、模型转换、页面操作、验证限制和问题台账见 [docs/README.md](docs/README.md)。

## 依赖说明

| 包 | 用途 | 必需？ |
| :--- | :--- | :--- |
| gradio | Web 界面 | ✓ |
| torch + torchvision | ResNet18 模型 / CPU 推理 | ✓ |
| opencv-python | 车道线检测 + 图像预处理 | ✓ |
| numpy | 数值计算 | ✓ |
| onnx | ONNX 模型导出 | 仅 prepare_models.py |
| acl (CANN) | NPU 推理 | 仅昇腾设备 |

## 使用建议

1. 先以 CPU 模式启动，体验车道线检测和场景分类
2. 使用清晰包含车道线的道路图像进行测试
3. 在「道路感知」页签上传图像，查看车道线叠加和场景标签
4. 在「系统信息」页签查看模型状态和检测参数
5. 不同场景（高速、城市、交叉口）测试场景分类效果
6. 在昇腾设备上运行，体验 NPU 加速效果
