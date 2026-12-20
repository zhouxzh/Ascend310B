# 案例 6：智能小车

## 智能小车的感知任务 {#src-experiment-case6-h1}

智能小车需要识别道路、估计自身位置、了解周围障碍物并规划运动。本案例将任务分成四个逐步扩展的实验。首先用静态道路图学习 CPU 图像处理和 NPU 推理，再用激光雷达建立二维地图，加入 RGB-D 深度相机构建三维地图与自主导航，最后利用神经网络为地图补充物体类别、实例和人员运动轨迹。

完成本案例后，学生应能够：

- 运行道路感知程序，解释车道线检测、场景分类与实际 NPU 后端。
- 理解里程计、IMU、激光雷达和深度相机怎样支撑定位、建图和避障。
- 通过静止实验比较点云分辨率、地图细节、传输速率与计算负载，并在教师监护下观察自主探索和返航。
- 根据数据集精度、推理延迟和实车资源选择适合 8T 开发板的感知模型，观察语义地图与人员轨迹。

首次实验只需要昇腾 310B 开发板、浏览器和一张测试图。后续实车实验使用 R550 底盘、M10P 激光雷达、Astra S 深度相机和 ROS 2 Humble；涉及电机运动时须由教师确认封闭场地，并能立即切断驱动。

![整车视觉感知系统的输入、处理与输出](img6/perception-architecture.png){#fig:case6-perception-architecture .case6-textbook-figure}

*图1　道路图像在 CPU 上提取车道线，在场景分类支路上执行 ResNet18。*

## 车道线检测和场景分类原理 {#src-experiment-case6-h9}

### 用边缘和直线找车道标线 {#src-experiment-case6-h11}

OpenCV 先将图像转成灰度并用高斯滤波抑制噪声，再用 Canny 找到亮度变化明显的边缘。感兴趣区域（ROI）默认保留画面底部 40% 的全宽矩形。概率 Hough 变换从这些边缘找线段，程序按斜率分左右，并用线段长度加权拟合。两侧都找到时，页面会绘出标线和两线之间的绿色区域。

![OpenCV车道线检测和叠加流程](img6/lane-detection.png){#fig:case6-lane-detection .case6-textbook-figure}

*图2　从边缘检测到左右车道线叠加。*

这一支路完全在 CPU 上运行，适合看得清标线的直道路面。弯道、阴影、磨损标线和路边的长直物体都可能造成漏检或误检。

### 用 ResNet18 输出场景类别 {#src-experiment-case6-h12}

ResNet18 将图像特征变为五类场景的分数。类别顺序由代码定义，依次为高速公路、城市道路、交叉路口、停车场和隧道。模型输入为经过 ImageNet 归一化的 `1 × 3 × 224 × 224` 张量。程序可用 NPU 运行 OM，也可在 NPU 初始化失败时用 PyTorch 在 CPU 上运行。

![ResNet18场景分类的预处理、后端选择及输出](img6/scene-classification.png){#fig:case6-scene-classification .case6-textbook-figure}

*图3　场景分类的预处理、推理后端和输出。*

首次实验使用 ImageNet 预训练骨干和随机初始化的五类分类头。可以用它确认程序能返回标签和分数。场景分类准确率需要经过训练并用独立标注数据测量。

## 在开发板上完成第一次道路感知 {#src-experiment-case6-h22}

在开发板上使用完整的教材仓库。首次安装执行 `git clone https://github.com/zhouxzh/Ascend310B.git ~/Ascend310B`。已有仓库请核对课程指定的提交，保留本地改动。

```bash
cd ~/Ascend310B/samples/case6 || exit 1
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/download_models.py &&
python scripts/download_models.py --check
```

脚本从 `models/manifest.json` 读取[固定版本](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case6)，按芯片选择本板文件。OM 分别保存在 `models/om/8T/` 和 `models/om/20T/`。看到本案例的算力和已校验文件数后再继续。`--check` 只在本地核对字节数和 SHA-256。镜像未同步时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。

需要课堂测试数据时，在同一目录运行 `python scripts/download_datasets.py`，再运行 `python scripts/download_datasets.py --check` 复核 `data/`。

下载成功后可直接使用 `models/om/<算力>/resnet18_scene.om`。手动转换和重新训练时另用目录，避免覆盖已校验的模型。

### 准备项目和板端环境 {#src-experiment-case6-h7}

继续使用同一个板端终端，确认以下两个文件存在。

```bash
cd ~/Ascend310B/samples/case6 &&
test -f setup.sh && test -f app.py
```

进入包含 `setup.sh` 和 `app.py` 的目录后再执行：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python --version
command -v atc
python -c "import acl; print(acl.__file__)"
npu-smi info
```

确认当前处于 `ascend`、课程环境的 Python 为 3.9.25，且 ATC 和 ACL 检查有输出。按课程板卡标签与查看到的 SoC 选择下列一条命令。用 `cat models/.active-tier` 确认下载的算力与本板一致。

```bash
# 8T / Ascend310B4
bash setup.sh --soc-version Ascend310B4

# 20T / Ascend310B1
bash setup.sh --soc-version Ascend310B1
```

脚本会安装依赖，并在模型缺失时生成 ONNX 和对应 SoC 的 OM。首次生成时检查 ATC 日志中的目标 SoC 和成功消息。若脚本提示跳过已有 OM，先确认它属于当前板卡。转换报错时先解决报错，再执行 `test -s "models/om/$(cat models/.active-tier)/resnet18_scene.om"` 检查文件。

### 启动并上传测试图 {#src-experiment-case6-h24}

如果已经下载[智能小车练习包](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/00d1b11533bba4dcdac7439f9191fc5cae1b9128/case6)，直接选用其中的课堂道路测试图，与下方链接是同一张合成道路图。

1. 在同一终端运行 `python app.py`。在电脑另开终端，把 `<开发板IP>` 换成实际地址，运行 `ssh -N -L 7860:127.0.0.1:7860 <开发板用户>@<开发板IP>` 并保持连接。浏览器打开 `http://127.0.0.1:7860`。在开发板本机浏览时可跳过 SSH 转发。
2. 在「道路感知」页签的「输入道路图像」上传[课堂测试图](img6/lane-demo-input.png)。这是一张只有两条清晰标线的合成图，用于检查处理流程。
3. 上传后会自动处理。需要重跑时点「开始感知」。在「车道线检测结果」观察左右标线和绿色填充，在「感知结果」确认出现车道线状态和场景分类分数。合成图没有真实道路类别。
4. 切换到「系统信息」，点「刷新」，核对显示的后端。如果显示 `CPU (PyTorch)`，仍可检查页面和车道线处理，但应回到启动终端查看 ACL 或 OM 的初始化日志。要确认 NPU 运行，系统信息应显示 NPU，且上传后的感知报告应成功返回并标出 NPU 后端。
5. 实验结束后，在启动终端按 `Ctrl+C` 停止服务。

![智能小车 Gradio 道路感知页面](img6/board-8t-ui.png){.case6-textbook-figure}

*图4　道路感知的页面布局。上传后在右侧读报告，在下方读车道线叠加图。*

### 用结果定位问题 {#src-experiment-case6-h26}

- 页面打不开时，先确认启动命令仍在运行，再核对开发板 IP 和端口。
- 页面打开却显示 CPU 时，分别确认 `import acl`、OM 文件和 SoC，然后看初始化日志。
- 清晰标线图有输出，换成弯道图后只找到一侧时，先比较两张图在矩形 ROI 内的标线形状，再考虑调 `CANNY_LOW/HIGH` 或 `HOUGH_THRESHOLD`。一次只改一项，重启后用同两张图复查。
- 基线模型的分类分数变化大时，先确认是否使用训练权重。提高分数阈值无法补足训练和独立验证。

### 验证板端运行结果 {#src-experiment-case6-board-evidence}

8T 与 20T 均已使用各自的原生 OM 在 CANN 8.0.0 环境执行道路测试图，并在复测中使用统一的 `ascend` Python 3.9.25 环境。首页能打开只代表 Web 服务启动成功，学生还需要提交图片并确认感知报告显示 NPU 后端。默认分类头未经训练，其输出用于流程演示，训练后的分类质量须用独立验证集计算。完整的双板环境与运行记录见[工程验收记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/09-validation-and-limitations.md)。

## 手动转换和训练扩展 {#src-experiment-case6-h15}

### 手动导出 ONNX 和转换 OM {#src-experiment-case6-h17}

ONNX 导出可在已安装依赖的开发机运行。ATC 转换仅在已激活 CANN 的开发板运行，并按本板选择 SoC。

```bash
python prepare_models.py --onnx-only

# 在 20T 开发板转换，8T 则使用 Ascend310B4
python prepare_models.py --soc-version Ascend310B1
```

导出的输入名为 `input`，形状为 `1,3,224,224`。转换完成后确认输出文件 `models/om/<算力>/resnet18_scene.om`，再用前面的上传步骤确认真实后端。模型文件已经存在时，命令默认复用；需要重新生成时使用下面的操作。

### 用训练权重重建模型 {#src-experiment-case6-h27}

用独立的训练集和验证集训练五类场景模型。训练标签索引应与 [`config.py`](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/config.py) 的类别顺序一致。先保留原始训练产物，再将训练好的 ResNet18 `state_dict` 放到 `models/checkpoints/resnet18_scene.pth`，用当前版本的脚本重建 ONNX 和 OM：

```bash
# 在 20T 开发板执行，8T 则使用 Ascend310B4
test -s models/checkpoints/resnet18_scene.pth &&
python prepare_models.py --force --soc-version Ascend310B1
```

当前脚本的 `--force` 将 ONNX 和 OM 写到 `models/experiments/scene/`，保留已有 PTH 和下载的发布模型。转换成功后，停止原服务，在 20T 上运行 `ASCEND_MODEL_TIER=20T CASE6_MODEL=experiment python app.py`，8T 将 `20T` 换成 `8T`。在系统信息中核对 OM 路径和 NPU 后端，再用独立验证集检查分类质量。直接运行 `python app.py` 恢复默认模型。

## 激光雷达定位与二维建图 {#case6-r550}

道路图片能够识别车道线，却无法单独确定机器人移动了多远。R550 的轮式里程计给出位移估计，惯性测量单元（IMU）提供角速度，扩展卡尔曼滤波（EKF）融合两者作为运动先验。激光雷达通过匹配周围障碍的扫描建立地图并修正位姿。ROS 2 的 TF 坐标变换把地图、车身和传感器坐标关联起来。

Gradio 图像感知程序独立运行，分类标签和车道线不会直接发送给电机。底盘接口、标定和速度安全配置见[底盘工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/06-r550-chassis-driver.md)。

### 纯激光雷达地图的含义 {#case6-lidar-mapping}

二维激光雷达在固定高度扫描，通过同步定位与建图（SLAM）将扫描和位姿更新到占用栅格。下图来自 8T 开发板实际完成的五目标探索。

![本次保存的纯激光雷达房间地图](img6/pure-lidar-map.png){#fig:case6-pure-lidar-map .case6-compact-figure}

*图5　纯激光雷达房间占用栅格地图。白色为空闲，黑色为占用，灰色为未知区域；已知格占 39.12%。*

该地图分辨率约 4 cm，已知格占 39.12%。五个目标成功说明实验达到设定任务数量，判断全房间覆盖还需要观察未知区域。

### 定位、路径规划与控制 {#case6-lidar-map-stack}

SLAM Toolbox 在线更新二维地图，EKF 提供连续运动估计。探索器 `explore_lite` 从已知空闲区与未知区的边界选择可达目标，Nav2 的全局规划器计算路径，局部控制器沿路径发布速度。

SmacPlannerHybrid 在位置和车头方向共同构成的状态空间中搜索满足最小转弯半径的路径。使用 REEDS_SHEPP 运动模型时可在狭窄空间前进和倒车。控制链通过碰撞预测、速度平滑和底盘独立保护检查运动指令。遇到 TF 过期、无可达目标或传感器故障时，应暂停、重新规划或停止任务。具体规划参数和故障处理证据见[纯雷达建图实测](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/08-r550-pure-lidar-mapping.md)和[导航工程记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/07-r550-native-navigation.md)。

### 二维雷达的感知盲区 {#case6-lidar-map-limits}

当前车载雷达扫描面离地约 0.22 m，低于扫描平面的鞋、线缆、门槛或宠物可能没有雷达回波。透明反光目标也可能漏检。单层二维地图无法表达悬空物、台阶、物体高度和人员语义。轮胎打滑和 IMU 误差还会影响位姿估计。

加入深度相机能够补充前向三维空间信息，但相机也有视场和测距限制。实车运动必须由现场人员监护，且能立即切断驱动。

## 扩展：RGB-D 感知与 ROS 2 图像通信 {#case6-rgbd-dds}

使用 Orbbec Astra S 短距离结构光相机补充二维激光雷达的高度信息。相机在 ROS 2 Humble 中发布 640×480 的 RGB 图像和 16 位毫米深度图，点云则由深度图及相机内参计算。先在 RViz2 中观察图像与点云，再考虑将深度感知接入导航。

### 深度相机的原理与选型 {#case6-rgbd-camera-selection}

普通 RGB 摄像头记录每个像素的颜色，深度相机还测量视野中物体表面的距离。RGB-D 相机同时提供彩色图和深度图，配合相机内参即可把图像中的像素还原到三维空间。对于智能小车，深度相机可用于补充二维雷达的高度信息，并为物体定位、空间检测和三维地图提供数据。

常见深度测量方案有三类：

**表2　深度感知技术及适用条件**

| 技术 | 工作原理 | 主要使用条件 |
| --- | --- | --- |
| 结构光 | 向物体投射已知红外图案，利用图案的变化计算距离 | 适合室内近距离测量；强环境红外光可能影响结果 |
| 双目立体视觉 | 匹配左右两个图像的对应像素，利用视差恢复深度；主动双目额外投射红外纹理 | 依赖图像匹配质量、基线和光照条件 |
| 飞行时间（ToF） | 测量发射光与接收反射光之间的飞行时间或相位变化 | 可用于无明显纹理表面，但受反射率、多路径干扰等因素影响 |

对于经过校正的双目相机，深度 `Z = fB/d`，其中 `f` 为焦距（像素），`B` 为两镜头基线，`d` 为左右图像的像素视差。基线和内参影响测距范围与精度。

本案例选用经过实车验证的 Orbbec Astra S 结构光相机，其厂家标称测距范围为 0.4～2 m，采用 USB 2.0 接入。在更换相机时，应核对近距离盲区、视场、USB 带宽和 ROS 2 Humble ARM64 驱动，并分别验证相机采集与模型推理。其他相机型号、厂家规格和 SDK 对照收录于[相机工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

### Astra S 驱动接入 {#case6-rgbd-driver}

本案例使用 Ubuntu 22.04、ROS 2 Humble 和 [ros2_astra_camera](https://github.com/ar-robotics/ros2_astra_camera/commit/4589ff05de252d3f15cfceea16df678daad7c922) 的 ARM64 OpenNI2 驱动。首先执行 `lsusb -d 2bc5:0402` 确认相机已被识别，然后安装 ROS 2 系统依赖、配置 USB 访问权限，并在独立 ROS 工作空间编译 `astra_camera_msgs` 与 `astra_camera`。

启动驱动后，应重点认识以下原始话题：

**表3　深度相机 ROS 2 原始话题**

| 话题 | 消息类型与含义 |
| --- | --- |
| `/camera/color/image_raw` | `sensor_msgs/Image`，RGB 彩色图 |
| `/camera/depth/image_raw` | `sensor_msgs/Image`，本设备为 16UC1 毫米深度 |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo`，深度相机内参 |
| `/camera/depth/points` | `sensor_msgs/PointCloud2`，XYZ 完整点云，按需启用 |

在开发板上使用 `ros2 topic list`、`ros2 topic info` 和 `ros2 topic hz` 检查话题。测量深度时还要使用已知距离的靶标核对实际单位、有效范围和误差。完整的换板安装命令与故障处理见 [Astra S 工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

### 从板端采集到桌面订阅 {#case6-rgbd-transport}

两种远程显示方式的区别在于数据如何到达电脑。SSH 转发需要额外序列化、压缩、解压和重新发布消息。ROS 2 原生 DDS 单播则让 Docker 中的 RViz2 直接订阅开发板上的话题。

![Astra S 深度相机到 RViz2 的 DDS 数据链路](img6/rgbd-dds-flow.png){#fig:case6-rgbd-dds-flow .case6-compact-figure}

*图6　Astra S 相机数据经 ROS 2 处理和 DDS 单播传输至 RViz2。*

RGB 与深度预览使用 JPEG 和 compressedDepth 传输，图像分辨率均保持 640×480。预览点云由降采样后的深度图及同步的相机内参生成。初次采用横纵各 4 倍降采样，网络继续优化后采用横纵各 8 倍降采样，预览点云为 80×60。原始深度图保持完整，可在昇腾 310B 板端进行计算；需要完整 XYZ 点云时可启用对应组件。

ROS 域采用 78，两端配置 Cyclone DDS 静态对等地址和单播端口，并为 Docker 映射 UDP 端口 26910～26929。配置和启动脚本位于 [astra_preview](https://github.com/zhouxzh/Ascend310B/tree/main/samples/case6/ros2/astra_preview)。在板端将 `board.xml` 复制为 `board.local.xml`，在电脑端将 `docker.xml` 复制为 `docker.local.xml`，再将副本里的示例 IP 修改为实际板卡和电脑地址。启动脚本优先读取本地副本，副本不会被 Git 跟踪。

### 两种显示方式的实测对比 {#case6-rgbd-benchmark}

同一块 Ascend310B4 / 8T 板通过 Wi-Fi 连接电脑，桌面订阅端接收频率如下。两组 DDS 配置均使用单客户端 18 秒采样。

**表4　不同传输方式的实测接收频率**

| 数据 | SSH 转发（Hz） | 初次 DDS（Hz） | DDS 继续优化（Hz） |
| --- | ---: | ---: | ---: |
| RGB 图像 | 1.63 | 9.49 | 15.03 |
| 深度图像 | 1.87 | 16.75 | 13.70 |
| 点云 | 1.29 | 3.92 | 16.20 |

压缩 RGB 与深度预览并将预览点云降至 80×60 后，桌面点云接收频率由 SSH 的 1.29 Hz 提升到 DDS 优化后的 16.20 Hz。但 RViz2 渲染约 31 FPS，即使没有新消息，也可以重复绘制最近的数据。学生应区分传感器采集频率、网络接收频率和渲染频率。

本次板端至电脑的 TCP 实测接收吞吐为 44.84 Mbit/s，说明网络适合传输必要的预览数据，完整的感知计算宜在板端完成。JPEG 编码、DDS 载荷、网络及全部测量参数见[相机传输实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

## 扩展：从深度图到单一分辨率三维地图 {#case6-rgbd-mapping-dataflow}

上一节测试了相机图像怎样传到电脑。本节将所有三维建图计算放在昇腾 310B，电脑仅使用 RViz2 显示板端输出。学生需要观察从深度图到点云、体素和导航的整个数据处理过程，理解为什么采集分辨率、点云密度、地图分辨率及传输频率是不同参数。

### 计算原始深度数据量 {#case6-depth-frame-size}

Astra S 在相机内部计算深度，通过 USB 向开发板输出 `16UC1` 图像，即每个像素使用 16 位无符号整数表示深度。本案例的深度单位为毫米，例如数值 800 表示约 0.8 m，无效像素按驱动定义处理。

只考虑原始像素，宽度 $W$、高度 $H$、每秒 $f$ 帧的深度图，单帧大小为 $B=W\times H\times 2$，数据速率为 $Bf$。

**表5　深度图分辨率与理论数据量**

| 分辨率 | 像素数 | 单帧（B） | 30 Hz（MB/s） | 30 Hz（Mbit/s） |
| --- | ---: | ---: | ---: | ---: |
| 640×480 | 307200 | 614400 | 18.432 | 147.456 |
| 320×240 | 76800 | 153600 | 4.608 | 36.864 |

这是按 16 位图像格式和设备配置帧率计算的载荷，不含 ROS 消息头及协议开销。将横纵各减半，原始像素量降为四分之一。学生应验证实际话题帧率，因为设备的配置帧率与应用侧接收频率可能不同。

前面测得板端到电脑 Docker 的 TCP 吞吐为 44.84 Mbit/s。如果按 30 Hz 原封不动地传输 640×480 深度图，单是深度像素的理论数据率已超过本次链路吞吐。这样的数据适合先在板端处理，再按 RViz2 的显示需求发送必要的数据。

### 深度图、点云和体素之间的关系 {#case6-depth-to-point-cloud}

设深度图中像素坐标为 $(u,v)$，把实际深度换成米 $Z$，结合深度相机内参 $f_x,f_y,c_x,c_y$，得到相机光学坐标系中的点：

$$
(X,Y,Z)=\left(\frac{(u-c_x)Z}{f_x},\frac{(v-c_y)Z}{f_y},Z\right)
$$

板端真实使用的点云消息 `sensor_msgs/PointCloud2` 中，已有预览实测每个采样位置占 16 B（包含 XYZ 坐标及布局填充）。将深度图展开为三维坐标后，每个采样位置的数据量从 2 B 变为 16 B。320×240 原始深度图的不同处理方式对应以下数据量。

**表6　点云降采样与单帧数据量**

| 点云分辨率 | 降采样方式 | 每帧采样位置 | 理论每帧点云载荷 |
| --- | --- | ---: | ---: |
| 320×240 | 原始像素投影 | 76800 | 1228800 B |
| 160×120 | 横纵各 2 倍 | 19200 | 307200 B |
| 80×60 | 横纵各 4 倍 | 4800 | 76800 B |

实际有效点数还取决于深度有效范围及反射情况。导航选择 80×60 点云，较少的点能减少板端投影、碰撞检查和地图更新的工作量。若以配置的 8 Hz 计算，80×60 点云载荷为 4.92 Mbit/s；完整 320×240 点云则达到 78.64 Mbit/s。这些是根据消息布局计算的载荷，不能直接当作网络实测速率。

OctoMap 进一步将点云融合为三维占用空间。本节从已经验证的 5 cm 三维体素分辨率出发，再进行 2.5 cm 对照，每轮都只运行一套板端三维地图。5 cm 指最小体素边长，因此墙、桌椅边缘和细小结构在显示时会呈现方块状。点云降采样也可能减少细小物体的可见点。这两项是本案例三维地图细节的明确影响因素，相机测距精度、标定及 TF 误差仍需要用实物分别验证。

二维 SLAM 另有 4 cm 的平面占用栅格，供全局导航使用。二维地图与三维地图承担不同的数据任务，三维建图全程使用同一套 5 cm OctoMap。

### 昇腾 310B 处理哪些数据 {#case6-board-only-mapping}

![昇腾 310B 板端融合建图与导航数据流](img6/board-mapping-flow.png){#fig:case6-board-mapping-flow .case6-textbook-figure}

*图7　昇腾 310B 板端融合建图与导航数据流。*

- **接收深度图和相机内参**在 310B 端完成，320×240@30 Hz（采集配置）。
- **计算导航点云**在 310B 端完成，80×60，导航支路配置 8 Hz。
- **定位及二维建图**在 310B 端完成，SLAM Toolbox，4 cm 栅格。
- **三维体素建图**在 310B 端完成，单一 2.5 cm OctoMap，5 cm 为对照基线；障碍记忆支路配置 0.5 Hz。
- **路径规划、避障与控制**在 310B 端完成，Nav2、explore_lite 与底盘驱动。
- **可视化**在电脑端完成，接收并显示板端已经生成的地图、点云、扫描及 TF。

三维占用图的二维投影与 SLAM 原始地图合并，供全局规划器和探索器使用。原始激光和深度点云继续参与实时障碍更新，局部移动窗口中的体素层用于保留近处三维障碍观测。电脑 Docker 不启动第二个 OctoMap 服务器，显示的是板端已经完成的三维地图。这条链路体现了边缘设备独立计算，同时使学生可以从传感器数据一路追踪到导航与显示结果。

### 单分辨率的体素精度对照实验 {#case6-single-resolution-voxel-comparison}

保持相同的 320×240 深度图、80×60 点云和 RViz2 转发配置，在同一台昇腾 310B 8T、同一静止环境分别运行 5 cm 和 2.5 cm 的单套 OctoMap。每轮禁电建图，节点启动后采样 60 秒，板端完成地图计算，电脑仅显示。两轮都成功保存地图，底盘没有非零速度写出。

**表7　OctoMap 体素分辨率实测对比**

| 实测指标 | 5 cm 体素 | 2.5 cm 体素 |
| --- | ---: | ---: |
| 相机生成点云频率 | 29.78 Hz | 29.80 Hz |
| 导航点云频率 | 6.99 Hz | 6.95 Hz |
| OctoMap 输入频率 | 0.478 Hz | 0.486 Hz |
| OctoMap 平均 CPU | 3.56% | 10.48% |
| 占用体素显示快照 | 236 | 761 |
| 三维八叉树节点数 | 5652 | 36124 |
| 保存的三维地图大小 | 2492 B | 10888 B |
| 板端无线平均发送速率 | 1.183 Mbit/s | 1.221 Mbit/s |

CPU 的 100% 对应一个逻辑核。体素边长减半使 OctoMap CPU 增加约 6.92 个百分点，而实际点云频率几乎不变。最终三维地图文件约为原来的 4.37 倍，无线平均发送速率只增加约 3.2%。八叉树可将占用情况一致的子体素剪枝成较大的父体素，所以 2.5 cm 地图的 761 个显示体素包含 760 个 2.5 cm 体素与一个 5 cm 父体素。这仍是一棵八叉树。在本轮静止场景下，2.5 cm 体素可以显示更细的占用结构，增加的板端计算负担仍然较小，故选取 2.5 cm 作为本节精细建图实验的单一分辨率。

2.5 cm 描述体素空间大小，实际测距精度还受原始深度误差、采样和定位影响。两轮是在相同静止场景独立采集的点云，没有用已知尺寸目标测量真实几何误差。静止比较用于选择体素分辨率，连续运动和返航通过下面的独立实车实验验收。

### 单分辨率建图的实车结果 {#case6-single-resolution-results}

本轮在同一 8T 设备上完成两轮板端独立建图、五目标自主探索和返航，均采用 5 cm 板端 OctoMap 和 4 cm SLAM 栅格，电脑端使用标准 RViz2 观察。

**表8　不同探索半径的实车测试**

| 实测项目 | 5 m 探索任务 | 3 m 探索任务 |
| --- | ---: | ---: |
| 成功探索目标 | 5 | 5 |
| 运行记录时长 | 228.26 s | 208.96 s |
| 融合地图已知面积 | 40.94 m² | 32.73 m² |
| 5 cm 三维地图文件 | 21115 B | 15173 B |
| Nav2 返航动作 | 成功 | 成功 |
| 返航位置估计误差 | 0.183 m | 0.155 m |
| 驱动保护停车并恢复 | 1 次 | 1 次 |

两轮均经 Nav2 完成返航、保存地图，最终底盘写零并释放串口。返航距离残差来自 SLAM/TF 估计，未使用外部测距设备校准；角速度反馈超调曾触发停止，程序完成一次受控恢复后继续探索。地图已知面积反映累计发现的区域，五个目标成功表示任务达到设定数量，房间实际覆盖程度仍应通过地图未知区域和现场环境检查确认。

在此前的非高清融合导航短时观察中，板端 SLAM 的 CPU 读数约 6.0%～18.5%，5 cm OctoMap 约 4.7%～5.5%，相机及点云组件约 28%、SSH 转发约 28%。CPU 的 100% 表示占用一个逻辑核心。此次观察显示三维建图本身、点云生成及数据转发是不同的计算开销来源，其中转发消耗值得关注。由于这些读数仅来自 `ps` 与一次 3 秒 `top` 采样，不能由此推断修改分辨率后整板 CPU 会下降多少。

随后采用 2.5 cm 单一板端 OctoMap 完成了 5 m 范围内五目标自主探索、自动返航及地图保存。最终返航位置估计误差为 0.153 m，融合二维地图已知面积 43.72 m²，三维地图文件 131099 B，程序退出码为 0。运动建图期间 654 个资源样本显示 OctoMap 平均 CPU 为 21.94%、P95 为 47.96%，板端可用内存最低 5682.86 MiB，无线平均发送速率 1.830 Mbit/s。实车运行期间有三次底盘保护恢复及三次导航目标失败后的重新规划，最后完成全部任务。相比静止实验，随着空间探索与八叉树规模增长，计算负载也随之增加。2.5 cm 是本节正式建图分辨率。

![Docker RViz2 显示最终融合二维地图、2.5 cm 三维占用体素、R550 模型及连续运动轨迹](img6/r550-fused-25mm-trace-rviz.png){#fig:case6-fused-25mm-rviz .case6-textbook-figure}

*图8　RViz2 显示的二维融合地图、2.5 cm 三维占用体素与实车轨迹。*

蓝色体素展示深度相机所观察到的空间障碍，平面栅格由激光雷达 SLAM 与深度障碍记忆生成，橙线为 TF 记录的探索轨迹，粉线为返航轨迹。机器人模型使用最终记录的返航位置和姿态。

### 纯雷达与深度融合导航的对照 {#case6-lidar-rgbd-comparison}

本轮，同一台 8T 开发板从相近的原点和朝向分别执行 5 m 范围五目标探索。两种模式均使用 Nav2、SLAM Toolbox、轮式里程计、IMU 和相同的历史经过点返航策略，融合模式另外将 Astra S 深度信息加入局部代价地图与全局障碍记忆，并建立 2.5 cm OctoMap。下表记录当时的实测基线。

**表9　纯雷达及融合导航工作流实测**

| 完整实车工作流对照 | 纯激光雷达 | 雷达与深度相机融合 |
| --- | ---: | ---: |
| 成功探索目标 | 5/5 | 5/5 |
| 自动返航 | 成功 | 成功 |
| 终点距起点（估计） | 0.100 m | 0.202 m |
| 探索与返航任务时长 | 298.57 s | 707.21 s |
| 地图 TF 轨迹折线长度 | 13.93 m | 22.68 m |
| 返航经过点（不含起点） | 5 | 8 |
| 二维地图已知面积 | 45.22 m² | 43.45 m² |
| 二维占用格数 | 2746 | 5486 |
| 三维地图 | 无 | 2.5 cm OctoMap |
| 相机组件平均 CPU | 未运行 | 27.94% |
| OctoMap 平均 CPU | 未运行 | 18.03% |
| 最低可用内存 | 5954.79 MiB | 5709.89 MiB |
| 显示在线期间无线平均发出速率 | 0.795 Mbit/s | 1.693 Mbit/s |

![两种模式使用相同返航方法的二维地图与实际运动轨迹](img6/r550-navigation-trajectory-comparison.png){#fig:case6-navigation-map-comparison .case6-textbook-figure}

*图9　纯激光雷达与雷达、深度相机融合模式的探索及返航轨迹。蓝线为探索，紫线为返航，绿色星标为起点，红色菱形为最终位置。*

纯雷达首次回程在障碍附近出现进退恢复超时，最终停于距起点 1.978 m 处。利用实际探索轨迹选择经过点，再交由 Nav2 规划返航，优化后两种模式均返回起点。图中蓝色和紫色曲线分别标出地图坐标 TF 记录的探索与返航轨迹，纯雷达记录 622 个位姿，融合记录 1458 个位姿。融合在最后一个返航目标发生一次底盘保护，程序完成取消、恢复及重新规划后成功返航。融合模式观察到更多占用格，选择了不同的探索区域，生成的历史经过点也更多。其本轮任务时间受到路径长度、局部规划恢复和 TF 时间同步影响；两种模式同用返航策略，可以比较系统工作流表现，实际测距精度仍需用独立标定实验评价。

深度相机补充了单层雷达扫描高度以外的障碍信息，并让系统能够建立三维占用地图。融合地图记录的占用格更多，学生可以观察桌椅和低矮障碍的空间结构；占用格数量并不能直接作为感知精度的评价。代价是增加相机点云生成、OctoMap 更新和数据传输费用，本次显示在线期间融合模式无线发送速率约为纯雷达模式的 2.13 倍。前置相机存在侧后视场缺口、近距缺测和对部分透明反光材料的测量限制，因此融合导航依然依赖雷达、里程计、IMU 与正确的传感器标定。

需要观察机器人车头视角时，可以在融合导航启动命令及电脑端 `run_live.sh` 中分别加入 `--rgb-preview`。RGB 在板端先节流至 5 FPS 再进行 JPEG 压缩，电脑 RViz2 同时显示实时画面与地图。静止检查中电脑端约收到 4.05 FPS。前述导航资源对照没有开启 RGB，学生可以独立测量开启它带来的数据量和 CPU 变化。

### 自主探索、返航与故障恢复 {#smart-car-mission-flow}

小车先通过串口、IMU 和传感器自检，建立初始二维地图。深度参与建图的模式在有有效深度测量时持续更新三维障碍记忆。随后探索器选择可达前沿目标，Nav2 完成全局规划、局部跟踪和碰撞监控。当达到五个目标、没有可达前沿或探索长时间无进展时，停止探索器并返航。纯雷达、融合和纯深度相机采用统一的任务策略，均优先直接规划至原点，受阻后沿本次探索记录的历史位置分段重新规划，每段仍由 Nav2 进行避障和路径规划。

![智能小车自主探索与自动返航程序流程](img6/smart-car-navigation-flow.png){#fig:smart-car-navigation-flow .case6-compact-figure}

*图10　智能小车自主探索、自动返航及地图保存流程。*

图中保存了可编辑的 [程序流程 DOT](img6/smart-car-navigation-flow.dot)。最终原点由 Nav2 动作结果确认到达，并记录地图坐标中的返航残差。该残差是 SLAM 估计量。对于实际要求厘米级停靠的任务，还需独立定位或停靠传感器验证。若只完成部分目标，即使返回原点也要单独记录探索未完成。

![智能小车驱动保护、任务暂停及自主故障恢复](img6/smart-car-fault-recovery-flow.png){#fig:smart-car-fault-recovery-flow .case6-textbook-figure}

*图11　智能小车驱动保护、任务暂停与故障恢复流程。*

图中可编辑源文件为 [故障处理 DOT](img6/smart-car-fault-recovery-flow.dot)。正常导航指令由平滑器限制前进 0.07 m/s、后退 0.05 m/s、角速度 0.22 rad/s；底盘独立指令保护分别为 0.10 m/s、0.08 m/s 与 0.401 rad/s。实际陀螺角速度达到 0.65 rad/s 持续 250 ms 或达到 0.85 rad/s 时停止。短时故障可在取消旧动作、确认静止与恢复传感器后重新使能，持续无进展或不可恢复故障则保持停驱。深度点云的传输时效与有效深度点比例分别统计，视野内无回波时继续使用激光雷达测量并等待新深度回波。

### 最新实车导航回归 {#smart-car-latest-regression}

本轮在 Ascend 310B4 / 8T 开发板上重新编译 ROS 2 底盘驱动和探索器，七项 CTest 集成用例全部通过。随后分别验证纯雷达和融合导航，每轮配置 5 m 探索半径和五个目标。

**表10　修复后两种导航模式实测**

| 最新成功轮的任务测量 | 纯激光雷达 | 激光雷达与深度相机融合 |
| --- | ---: | ---: |
| 探索目标 | 5/5 | 5/5 |
| 原点返航动作 | 成功 | 成功 |
| 历史返航点（不含原点） | 0 | 4 |
| 位姿记录末时刻（从会话启动计） | 343.214 s | 284.578 s |
| 返航阶段位姿记录跨度 | 117.605 s | 98.875 s |
| 地图 TF 轨迹折线长度 | 14.827 m | 12.045 m |
| 最终距起点（SLAM 估计） | 0.128 m | 0.143 m |
| 底盘保护停车 | 0 次 | 0 次 |
| 二维地图已知面积 | 50.87 m² | 40.48 m² |
| 2.5 cm 三维地图文件 | 未启用 | 98319 B |
| 有效采样点非空的深度帧 | 未启用 | 1340/1340 |

纯雷达成功轮采用直接返航。随后融合测试中曾出现深度点云有效点比例误判、无回波导致启动等待以及直接返航在起点附近受阻。程序增加了深度质量与时间戳的独立诊断，允许激光地图先启动；融合碰撞预测时域调整至 1.5 s，并恢复优先沿历史点返航。最后一轮完成五个探索目标、四个历史返航点及原点动作，共十次成功，退出码为 0。两轮最终均连续写出零速并释放串口。

不同测试会话的实际起点、朝向和障碍环境可能不同。上述数据适合说明任务流程的可运行性，以及为何应根据真实失败证据调整导航协调策略。它不能作为传感器独立消融实验的结论。

### 纯深度相机的自主导航 {#smart-car-depth-navigation}

Astra S 的深度视场覆盖车头前方约 58.4°，使用单台相机时，侧后方的环境需要通过转向观察。程序将 80×60 点云的真实水平距离投影成前向虚拟扫描，保留没有回波的角度为未知。三维点云进入 OctoMap 及 Nav2 的障碍物检测。前进必须获得近期有效距离数据，原地观察由 Nav2 的 Spin 行为与碰撞监控联合控制，禁止倒入未经感知的后方区域。

纯深度初期尝试使用虚拟扫描和 SLAM Toolbox 进行定位。实车旋转中观察到地图覆盖很小，定位不够稳定。最终方案采用轮式里程计和 IMU 的 EKF 位姿累计真实深度点云，直接生成三维占用地图和二维投影。该方案实现了深度相机独立的短距离探索与返航，不需要物理激光雷达，长距离的定位漂移与视觉回环仍可继续研究。

三种模式的运行入口如下。纯深度模式自动启用三维投影地图；三者均执行先直接规划返航、受阻后使用本次历史点的策略。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1

# 纯激光雷达
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --supervised --explore-radius 5 --max-explore-goals 5

# 激光雷达与深度相机融合
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --supervised --explore-radius 5 --max-explore-goals 5 \
  --depth-width 320 --depth-memory --octomap-resolution 0.025

# 纯深度相机
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor depth --supervised --explore-radius 5 --max-explore-goals 5 \
  --depth-width 320 --octomap-resolution 0.025
```

上述实车实验需要现场监护。完成一轮后确认底盘停驱、串口释放，再启动下一模式。

### 三种传感器统一任务实测 {#smart-car-three-sensor-regression}

**表11　三种传感器模式统一回归测试**

| 最终通过轮 | 纯激光雷达 | 雷达与深度融合 | 纯深度相机 |
| --- | ---: | ---: | ---: |
| 探索目标 | 5/5 | 5/5 | 5/5 |
| 直接返航 | 成功 | 成功 | 成功 |
| 历史辅助经过点 | 0 | 0 | 0 |
| 第五目标至原点动作成功 | 36.32 s | 31.46 s | 68.33 s |
| 位姿记录末时刻（含部分清理） | 231.12 s | 245.52 s | 433.52 s |
| 轨迹折线长度 | 11.00 m | 9.26 m | 6.81 m |
| 返航坐标残差 | 0.134 m | 0.151 m | 0.111 m |
| 定位方式 | 激光 SLAM | 激光 SLAM | 轮式里程计与 IMU 的 EKF |
| 驱动保护恢复 | 0 次 | 0 次 | 3 次 |
| 二维已知面积 | 40.12 m² | 37.96 m² | 19.06 m² |
| 三维地图文件 | 未启用 | 84793 B | 89319 B |
| 退出码 | 0 | 0 | 0 |

三种模式均自主完成五个目标并直接返航，没有使用历史经过点辅助。8T 板端第二轮 ROS 2 集成测试 8/8 通过，包括独立的深度驾驶伪串口用例。纯深度相机通过轮累计接收 2028 帧新鲜点云，其中 1897 帧包含有效距离采样。初始观测旋转 6.457 rad，三次转向超速保护均恢复后继续任务。融合模式完成返航后，Nav2 生命周期顺序清理通过。

由于三轮实际起点、朝向与路径可能不同，并且纯深度相机使用 EKF 里程计定位，三个残差表示各自定位系统中的坐标估计，不能作为外部测量的实际物理返航误差。独立定位精度与相同起点条件下的多轮任务成功率，可用于后续实验深入比较。

### RGB-D SLAM 定位与建图实验 {#smart-car-rgbd-slam}

轮式里程计和 IMU 的 EKF 能连续提供运动估计，但轮胎滑移和角速度积分误差会累积。RTAB-Map 使用彩色图像特征与对齐深度建立视觉空间约束，通过位姿图优化修正运动估计，并在满足回环匹配条件时加入回环约束。本实验把原有 EKF 作为 RTAB-Map 的运动先验，使用优化后的 `map → odom_combined` TF 和 RTAB-Map 二维占用地图进行规划。

![RGB-D 图优化定位、地图和导航数据流](img6/smart-car-rgbd-slam-flow.png){#fig:smart-car-rgbd-slam .case6-textbook-figure}

*图12　RGB-D 图优化定位、融合地图与导航数据流。*

图中虚拟扫描使用实际深度测量判断前方障碍。为了避免开阔方向缺少障碍回波而导致底盘长时间零速，程序另外将相机实际测得的地面和障碍点生成观测有效性扫描。Nav2 的障碍输入与底盘有效性输入使用各自的话题，未测得距离的区间保持 NaN。可编辑架构图见 [DOT 源文件](img6/smart-car-rgbd-slam-flow.dot)。

在已安装 ROS 2 Humble 的 ARM64 板端可以通过以下命令下载、校验并安装独立 RTAB-Map 软件包目录，然后运行纯深度导航的 RGB-D SLAM 模式。

```bash
cd ~/Ascend310B/samples/case6
bash ros2/src/ascend_r550_navigation/prepare_rtabmap.sh
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor depth --localization rtabmap --supervised \
  --explore-radius 5 --max-explore-goals 5 \
  --depth-width 320 --octomap-resolution 0.05
```

将 `--localization rtabmap` 改为 `--localization wheel-imu` 可以运行原有的 EKF 定位基线。每轮导航从新地图开始，并保存位姿记录、深度质量、资源使用情况与地图。RTAB-Map 模式额外保存位姿图数据库。使用 `reference_lidar.py` 在两次静止状态下采集独立激光扫描，估计原点附近的物理位移，比较地图坐标残差与独立参考误差。完整任务中，物理激光雷达不参与规划和控制。

本轮，8T 板端完成 RTAB-Map 0.23.13 的 ROS 封装和 0.23.14 核心库部署，禁电联调生成 108×64 网格，其中 1890 个已知格，六个 Nav2 生命周期节点均成功激活。随后两种定位方案分别完成五目标自主探索与直接返航。

**表12　EKF 与 RTAB-Map 实车完成轮对比**

| 实车完成轮指标 | EKF 里程计与 IMU | RTAB-Map |
| --- | ---: | ---: |
| 成功探索目标 | 5/5 | 5/5 |
| 地图坐标返航残差 | 0.114 m | 0.164 m |
| 独立参考终点位移 | 0.158 m | 0.455 m |
| 位姿记录末时刻 | 566.525 s | 330.593 s |
| 地图坐标轨迹长度 | 7.867 m | 6.497 m |
| 三核 CPU 平均使用率 | 76.50% | 95.19% |
| 进程树平均 RSS | 617.49 MiB | 961.10 MiB |

RTAB-Map 完成轮地图相对里程计产生约 0.292 m 的平移修正。两个完成轮路径和恢复配置不同，耗时差异无法直接归因于定位算法。基线增加转向观察与失败前沿切换后完成任务，RTAB-Map 在相同恢复策略复测中只完成 1/5 个目标，自动返航失败，独立参考终点位移为 0.823 m。上述数据支持当前继续以 EKF 作为默认纯深度导航方案，并将 RTAB-Map 作为视觉图优化实验。实际定位精度仍需通过多轮可重复的物理参考测量评价。

进一步优化保留 EKF 的连续运动约束，将 RTAB-Map 检测频率降至 1 Hz，并限制回环距离和视觉配准内点数。里程计坐标中的真实深度占用投影补充视觉地图的未知区域，实时深度障碍层继续负责避障。实测曾出现旧深度投影将视觉地图中可通行的原点标为障碍，因而调整了地图融合优先级。两轮融合地图试验均完成 5/5 探索，但返航尚未完全成功；其中第二轮图优化修正保持为零，终点独立参考位移为 0.899 m，故障为驱动恢复后的命令握手异常。该故障的修正需通过伪串口及实车复测确认。

RTAB-Map 也可配合物理激光雷达使用。将传感器参数改为 `--sensor lidar` 时采用激光 ICP 建立地图；改为 `--sensor fusion` 时使用激光 ICP 修正邻接位姿，以 RGB 外观生成回环候选，并将实时深度障碍信息加入导航。三种方式均从轮式里程计与 IMU 的 EKF 得到运动先验。

返航位置动作完成后，小车还应恢复启动时的车头方向。程序增加专用 Nav2 Spin 航向对齐，通过 IMU 角速度估计制动提前量，转向停止并稳定后同时校验地图位置和航向。纯激光 RTAB-Map 第一次实车位置残差为 0.208 m，但独立参考显示车头偏差 −94.30°。采用闭环航向对齐后完成新一轮五目标任务，地图位置残差 0.091 m、航向误差 −2.77°，独立参考位置偏差 0.101 m、航向差 1.69°。

融合导航的近障恢复还需要考虑运动方向。实车记录显示，前方障碍进入碰撞预测足迹时，Nav2 Humble 的静态重叠检测可能持续拦截后退指令。融合模式采用固定版本 Nav2 Humble 1.1.20 的源码补丁，在后退速度不超过 0.05 m/s、无转向的条件下允许车辆脱离当前足迹内的前方障碍，同时继续检查后方和整个倒车路径内的障碍。板端构建命令如下。

```bash
cd ~/Ascend310B/samples/case6
bash ros2/src/ascend_r550_navigation/prepare_collision_escape.sh
```

脚本从固定的上游提交构建独立组件并运行多边形碰撞预测回归测试，复用现有 ROS 2 环境与 Docker 镜像。

### RTAB-Map 三种建图方案的实车对比与选型

三种模式均在 8T 开发板上从空地图开始，使用五目标自主探索和直接返航，通过停车前后的独立雷达扫描评价位置与航向。每轮的原点由启动姿态确定，独立参考误差采用该轮的起点。验收阈值采用位置偏差不超过 0.25 m、航向误差绝对值不超过 0.15 rad（约 8.59°）。

**表13　RTAB-Map 三种传感器配置的实车任务与资源实测**

| 指标 | 纯激光 | 雷达与 RGB-D 融合 | 纯 RGB-D |
| --- | ---: | ---: | ---: |
| 成功探索目标 | 5/5 | 5/5 | 5/5 |
| 直接返航及航向动作 | 完成 | 完成 | 完成 |
| 地图位置残差（m） | 0.091 | 0.156 | 0.203 |
| 独立位置误差（m） | 0.101 | 0.142 | 0.209 |
| 独立航向误差（°） | 1.69 | 14.89 | −0.07 |
| 三核 CPU 平均使用率 | 50.93% | 92.99% | 82.97% |
| RTAB-Map 单核 CPU 平均使用率 | 19.16% | 38.20% | 30.55% |
| 进程树平均 RSS（MiB） | 518.11 | 999.52 | 941.91 |
| 位姿记录末时刻（s） | 268.02 | 464.53 | 590.54 |
| 轨迹长度（m） | 9.23 | 14.19 | 11.85 |
| 物理双项验收 | 通过 | 航向待改善 | 通过 |

三轮的探索路径不同，任务时长用于描述实际整车完成情况。纯激光雷达有完整的周向观测，能够依靠几何特征进行持续配准，板端的平均 CPU 开销最低。加入 RGB-D 后可以观察激光扫描平面以下的部分障碍，提供三维地图及视觉语义信息，但同步、深度处理和图优化使计算开销增加；视觉特征不足也可能导致回环被拒绝。纯 RGB-D 受限于 Astra S 前向窄视场，开阔方向可能缺少有效深度测量，需通过转向观察和已建图的可通行区域进行恢复。

在仅比较 RTAB-Map 的三种传感器配置时，纯激光配置取得了最低的计算资源占用和较小的返航位置误差。不过主导航方案的最终选择还需要与此前已完成实车验证的 SLAM Toolbox 对照。

纯深度降载复测将 RTAB-Map 地图分辨率由 2.5 cm 调整到 5 cm，关闭图优化建图内部三维栅格，外部 OctoMap 采用 5 cm 三维体素，同时保留 5 Hz 实时深度障碍点云。首轮降载累计完成 4/5 后由操作员终止，三核 CPU 平均降至 81.61%，没有发生驱动保护停机。当前朝向缺少有效深度时，可在已观测的空闲通行区域使用 0.04 m/s 限速恢复，并持续核验地图、位姿与传感器时效。结合此恢复方式的完整复测完成 5/5 和直接返航，独立扫描配准内点比例 94.88%、RMSE 0.0408 m，物理位置与航向双项通过。

**表14　纯深度 RTAB-Map 降载优化前后对比**

| 纯深度 RTAB-Map 指标 | 优化前完整轮 | 降载与恢复优化后完整轮 |
| --- | ---: | ---: |
| 三核 CPU 平均使用率 | 98.47% | 82.97% |
| 进程树平均 RSS（MiB） | 1241.76 | 941.91 |
| RTAB-Map 单核 CPU 平均使用率 | 44.32% | 30.55% |
| 位姿记录末时刻（s） | 1176.54 | 590.54 |
| 驱动保护恢复次数 | 7 | 0 |
| 独立位置误差（m） | 0.320 | 0.209 |
| 独立航向误差（°） | −2.21 | −0.07 |

不同轮次的路径及场地起点存在差异。结果表明较粗的规划地图与短时恢复策略在本次实车试验中改善了计算负载和完成任务的能力，后续应进行相同路线的多轮重复测试。

### SLAM Toolbox 与纯激光 RTAB-Map 的对比和方案选择

两者都可以利用二维激光扫描和轮式里程计、IMU 提供的运动先验建立位姿图，通过扫描匹配和图优化调整机器人位姿。本案例的 SLAM Toolbox 使用异步建图与 Ceres 求解，RTAB-Map 使用 ICP 修正相邻扫描之间的位姿关系。SLAM Toolbox 支持序列化位姿图、继续建图和定位；RTAB-Map 以统一的数据库保存位姿、扫描和约束，并支持扩展至 RGB-D 和三维激光雷达等传感器。[SLAM Toolbox 上游说明](https://github.com/SteveMacenski/slam_toolbox/blob/ros2/README.md)、[RTAB-Map ROS 接口说明](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_slam/doc/rtabmap.md)。

**表15　SLAM Toolbox 与纯激光 RTAB-Map 实车任务对比**

| 配置和实车指标 | SLAM Toolbox | 纯激光 RTAB-Map |
| --- | ---: | ---: |
| 地图栅格分辨率 | 4 cm | 2.5 cm |
| 五目标自主探索 | 5/5 | 5/5 |
| 直接返航 | 成功 | 成功 |
| 第五目标至原点位置动作完成 | 36.32 s | 35.51 s |
| 位姿记录末时刻 | 231.12 s | 268.02 s |
| 轨迹长度 | 11.00 m | 9.23 m |
| 已知地图面积 | 40.12 m² | 33.70 m² |
| 地图位置残差 | 0.134 m | 0.091 m |
| 独立位置误差 | 未采集 | 0.101 m |
| 独立航向误差 | 未采集 | 1.69° |

本表选用两种方案各自的实车成功轮。RTAB-Map 轮增加了闭环航向对齐，SLAM Toolbox 历史轮在原点位置动作完成后结束。两轮没有使用同一路线，地图覆盖也不同。2.5 cm 栅格是 RTAB-Map 本次的配置值，代表地图显示更细；实际定位精度仍取决于扫描匹配及约束质量。纯激光 RTAB-Map 的成功轮数据库只记录到相邻节点约束，尚无非邻接回环约束证据，因此无法将终点精度优势归因于回环检测算法。

为比较计算资源，在同一台 8T 板上保持小车静止、关闭电机使能，分别执行 45 秒导航联调。两轮采用相同的雷达和 Nav2 链路，底盘实际非零速度帧均为 0。

**表16　纯激光两种 SLAM 框架静止资源占用**

| 静止联调指标 | SLAM Toolbox | 纯激光 RTAB-Map |
| --- | ---: | ---: |
| 建图进程平均 CPU（单核为 100%） | 3.32% | 13.59% |
| 建图进程平均 RSS | 26.18 MiB | 156.96 MiB |
| 导航进程树平均 CPU（单核为 100%） | 99.74% | 101.38% |
| 导航进程树平均 RSS | 344.03 MiB | 467.63 MiB |
| 三核总体平均 CPU | 50.22% | 47.16% |
| 已知地图面积 | 13.24 m² | 19.39 m² |

RTAB-Map 静止地图覆盖更大，但两种实现的栅格分辨率、测距上限和空闲格生成规则不同，尚无环境真值证明哪张地图更准确。SLAM Toolbox 建图进程 CPU 和内存明显较低，整套导航进程 CPU 接近，而内存占用相差约 124 MiB。三核总体 CPU 还包含其他后台任务。静止联调不能替代运动过程的资源对照。

纯激光条件下，SLAM Toolbox 的任务完成率已有实车验证，建图模块资源占用低，适合在 8T 板上与深度避障和语义识别同时运行。闭环航向对齐与统一返航逻辑由 `native_room.py` 管理，两种建图后端均可使用，后续需要在 SLAM Toolbox 模式下进行新一轮独立终点复测。

使用本案例的主导航模式时，执行以下命令。对照 RTAB-Map 时将 `--localization wheel-imu` 改为 `--localization rtabmap`，其余导航参数保持一致。在纯激光模式下，`wheel-imu` 参数选择 SLAM Toolbox 与轮式里程计、IMU 的 EKF 运动先验组合。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --supervised \
  --explore-radius 5 --max-explore-goals 5
```

### 两套建图框架在三种传感器配置下的综合对照

同样使用雷达与深度相机时，融合的位置有所不同。SLAM Toolbox 通过二维激光扫描完成定位和建图，RGB-D 点云用于独立深度障碍层以及 OctoMap 三维地图；RTAB-Map 融合模式还使用 RGB 外观提出回环候选，利用激光 ICP 修正邻接约束并进行几何验证。两种方案均可生成用于导航的二维地图，并结合深度信息补充环境障碍物。纯 RGB-D 条件下，本案例曾尝试将前向深度投影转换为虚拟 `LaserScan`，作为 SLAM Toolbox 的输入；RTAB-Map 则直接采用 RGB-D 视觉特征与深度建立空间约束。[深度转二维扫描说明](https://github.com/ros-perception/depthimage_to_laserscan)、[RTAB-Map 的多传感器配置](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_slam/doc/rtabmap.md)。

为便于对照，下表中的融合模式均启用 RGB-D，纯深度模式仅使用 RGB-D。融合 SLAM Toolbox 接入独立深度障碍层与 OctoMap，融合 RTAB-Map 使用激光 ICP 与 RGB-D。纯深度 SLAM Toolbox 使用虚拟扫描，纯深度 RTAB-Map 使用视觉图优化。

**表17　两种 SLAM 框架在三种传感器配置下的探索及返航结果**

| 模式与建图框架 | 探索目标 | 直接返航 | 会话末时刻（s） |
| --- | ---: | --- | ---: |
| 纯激光 SLAM Toolbox | 5/5 | 成功 | 231.12 |
| 纯激光 RTAB-Map | 5/5 | 成功 | 268.02 |
| 融合 SLAM Toolbox | 5/5 | 成功 | 245.52 |
| 融合 RTAB-Map | 5/5 | 成功 | 464.53 |
| 纯深度 SLAM Toolbox | 0/5 | 未开始 | — |
| 纯深度 RTAB-Map | 5/5 | 成功 | 590.54 |

**表18　两种 SLAM 框架在三种传感器配置下的返航误差**

| 模式与建图框架 | 地图残差（m） | 独立位置误差（m） | 独立航向偏差（°） |
| --- | ---: | ---: | ---: |
| 纯激光 SLAM Toolbox | 0.134 | 未采集 | 未采集 |
| 纯激光 RTAB-Map | 0.091 | 0.101 | 1.69 |
| 融合 SLAM Toolbox | 0.151 | 未采集 | 未采集 |
| 融合 RTAB-Map | 0.156 | 0.142 | 14.89 |
| 纯深度 SLAM Toolbox | 未测得 | 未采集 | 未采集 |
| 纯深度 RTAB-Map | 0.203 | 0.209 | −0.07 |

SLAM Toolbox 的融合成功轮已完成 5/5 探索和自动返航，原点位置动作历时 31.46 秒；RTAB-Map 融合成功轮为 54.71 秒。两轮的融合地图已知面积分别为 37.96 m² 与 50.18 m²，地图分辨率与探索轨迹不同。RTAB-Map 的本轮数据库包含 11 条类型 1 的全局回环约束，表明确实利用了跨时刻的回环信息；但其独立航向偏差仍超出验收范围。历史 SLAM Toolbox 轮未执行后续加入的专项航向对齐及独立测量。

在相同停车位置重新进行两轮 45 秒融合禁电联调，使用 320×240 深度图、5 cm OctoMap 和开启 RGB 预览的当前运行配置。两轮均成功启动并输出地图，串口实际发送的非零速度帧为 0。

**表19　融合两种 SLAM 框架静止资源占用**

| 融合静止联调指标 | SLAM Toolbox | RTAB-Map |
| --- | ---: | ---: |
| 建图进程平均 CPU（单核为 100%） | 4.26% | 34.43% |
| 建图进程平均 RSS（MiB） | 27.68 | 237.18 |
| 导航进程树平均 CPU（单核为 100%） | 201.77% | 202.43% |
| 导航进程树平均 RSS（MiB） | 684.67 | 876.93 |
| 相机进程树平均 CPU（单核为 100%） | 72.01% | 46.95% |
| 三核总体平均 CPU | 88.43% | 84.98% |

SLAM Toolbox 配置的 RGB 图像为 640×480，RTAB-Map 为与深度对齐的 320×240，且 RTAB-Map 预览节流为 1 Hz。不同相机和预览负载使整机 CPU 不宜直接归因于建图算法；同场景建图节点的资源统计仍显示 SLAM Toolbox 的建图开销较低，整套运行进程的内存也更少。

纯深度的 SLAM Toolbox 曾执行三轮实车，均未完成第一个探索目标。三轮最终二维 SLAM 图已知面积分别约 0.181、0.258 和 0.014 m²。第三轮完成约一周原地观测后仍未能获得可用的二维扫描建图，另外的深度三维投影则覆盖约 7.77 m²。失败还涉及角速度保护、回波不足以及控制器低速转向停滞，不能归结为单一定位算法。Astra S 只有前向有限视场，因此将深度压缩为二维扫描会丢失 RGB 外观和三维几何信息，实际相邻扫描可用于匹配的公共区域也较小。RTAB-Map 的优化后完整轮覆盖 17.30 m² 图优化地图和 24.21 m² 融合地图，位姿图数据库记录了 40 条全局回环约束，并完成独立位置与航向双项验收。

纯深度还可以使用独立的轮式里程计、IMU EKF 与 OctoMap 投影基线。该基线历史成功轮完成 5/5 探索和返航，实际终点位移 0.158 m，平均三核 CPU 为 76.50%，进程树平均 RSS 为 617.49 MiB。优化后的纯 RGB-D RTAB-Map 是具有视觉回环校正能力的方案，平均三核 CPU 为 82.97%、RSS 为 941.91 MiB，独立物理位置及航向均通过验收。两轮路径和航向策略不同，EKF 基线缺少同行驶条件下的物理航向测量，因而不宜作绝对精度排名。

- **纯激光二维导航**采用 SLAM Toolbox。已完成实车探索与返航，建图进程资源占用低。
- **雷达与深度融合导航**采用 SLAM Toolbox + 独立深度障碍层及 OctoMap。雷达建图保持轻量，可同时获得三维障碍信息，历史任务成功。
- **无物理雷达的纯 RGB-D SLAM**采用 RTAB-Map。虚拟扫描 SLAM Toolbox 历史三轮均失败，视觉图优化版本已完成五目标及独立返航双项验收。
- **需要视觉回环、跨模态位姿图及数据库**采用 RTAB-Map。可共同利用激光几何和 RGB 外观约束，保留图优化数据库以供后续分析。

**8T 小车默认采用 SLAM Toolbox 激光二维建图，按需加入独立深度避障及三维建图；纯 RGB-D 定位建图采用 RTAB-Map。** 该选择兼顾实际任务完成率、资源开销和后续多传感器扩展。两套框架均保留运行入口；纯深度 SLAM Toolbox 的虚拟扫描试验属于历史失败路线，当前 `--sensor depth --localization wheel-imu` 入口使用 EKF 与 OctoMap。

在已经配置好 ROS 2、底盘和传感器的板端，可以使用以下三组命令分别运行推荐方案。

```bash
# 纯激光 SLAM Toolbox
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --supervised \
  --explore-radius 5 --max-explore-goals 5

# 激光 SLAM Toolbox + 深度避障与三维建图
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --supervised \
  --explore-radius 5 --max-explore-goals 5 --depth-width 320 --octomap-resolution 0.05

# 纯 RGB-D RTAB-Map
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor depth --localization rtabmap --supervised \
  --explore-radius 5 --max-explore-goals 5 --depth-width 320 --octomap-resolution 0.05
```

### 车载中文语音提示 {#smart-car-voice-prompts}

小车的 USB 音频设备支持本地语音提示。通过 `--voice` 启用前进、转向、倒车、开始探索、自动返航、故障恢复和任务结束提示，倒车时播报“倒车，请注意”。程序使用预先生成的中文 WAV 文件异步播放，日志记录各播放动作的退出状态，避免语音阻塞导航控制。

省略 `--voice` 时默认关闭语音。导航运行期间，可在板端另开终端，通过 ROS 2 服务关闭或重新开启播报。

```bash
cd ~/Ascend310B/samples/case6
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml"
ros2 service call /room/voice_enabled std_srvs/srv/SetBool "{data: false}"
ros2 service call /room/voice_enabled std_srvs/srv/SetBool "{data: true}"
```

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor depth --localization rtabmap --supervised \
  --explore-radius 5 --max-explore-goals 5 --depth-width 320 \
  --octomap-resolution 0.025 --voice --rgb-preview
```

桌面 RViz 对应使用 `ros2/rviz/run_live.sh --rgb-preview` 并指定开发板 SSH 地址及密钥。板端已实际播放返航提示，现场确认听到中文声音。通过 `amixer -c Device sget PCM` 查看 USB 声卡音量，本次根据现场反馈调至 100%。

### 从零构建智能小车 Docker 显示环境 {#smart-car-docker-setup}

电脑端使用同一镜像 `smart-car:humble` 查看纯雷达和 RGB-D 融合地图。先启动 Docker Desktop 并打开 WSL Ubuntu，拉取固定的官方 ROS Humble 桌面基础镜像，再在案例目录执行构建。

```bash
docker pull --platform linux/amd64 \
  osrf/ros:humble-desktop@sha256:fb07245b32187d74350be25323d8ad2f8ca5c25c325759911a1eff2267a49c1e
cd /path/to/Ascend310/samples/case6
docker build --platform linux/amd64 -t smart-car:humble ros2/astra_preview
docker run --rm --pull=never smart-car:humble bash -lc \
  'source /opt/ros/humble/setup.bash && ros2 pkg prefix rviz2 && ros2 pkg prefix octomap_server'
```

首次构建后直接复用该镜像。板端导航启动后，在 WSL 运行 `bash ros2/rviz/run_live.sh board-user@192.0.2.10`，将示例账号和 IP 替换为实际开发板账号和地址。查看器只接收导航数据，不启动另一个运动控制节点。清理旧 ROS 应用镜像和相关构建缓存后，从 Docker Hub 重新下载基础镜像的 11 个层、安装依赖并完成 ROS 包检查，重新启动 RViz2 验证了实时地图显示。

### 学生实验：测量板端数据链路 {#case6-hybrid-mapping-experiment}

先完成前面的相机和导航依赖准备，确认小车停驱，使用同一套 5 cm OctoMap 配置运行融合导航禁电观察。该模式启动真实数据处理链路，底盘没有运动输出。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --rgbd --depth-width 320 --depth-memory --octomap-resolution 0.025 --check-seconds 90
```

电脑使用已有的 RViz2 启动脚本，地址按当前板卡 IP 替换。

```bash
cd /path/to/Ascend310/samples/case6
bash ros2/rviz/run_live.sh board-user@192.0.2.10
```

在另一个板端终端加载 ROS 环境，使用实际运行的本机 ROS 域采样话题。

```bash
cd ~/Ascend310B/samples/case6
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml"
timeout 8 ros2 topic bw /camera/depth/image_raw
timeout 8 ros2 topic bw /room/depth_navigation
timeout 8 ros2 topic hz /room/octomap_points
```

记录原始深度速率、点云载荷、OctoMap 输入频率、相关节点 CPU 占用和图像效果。观察已知墙面与纸箱，区分相机缺测、点云采样不足、体素量化及 TF 错位。然后保持相同场景和原始点云输入，将 `--octomap-resolution` 改为 `0.05` 重复实验，核查表中的变化趋势。再保持体素分辨率不变，尝试不同深度采集分辨率，对比有效帧率和负载。每轮只改变被测参数，才能判断实际影响。

实车运动实验在有现场监护的条件下，由教师确认场地并使用 `--rgbd --depth-width 320 --depth-memory --octomap-resolution 0.025 --supervised --explore-radius 5.0 --max-explore-goals 5` 任务入口。完成后读取成功目标数量、返航状态、停止记录与地图文件。学生需要能解释为什么选择当前分辨率，为什么必须确认动态数据的时间同步，以及为什么渲染速度、建图更新率和感知精度必须分别评价。

完整实车数据和历次传输对照记录见[案例 6 导航实测](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/13-r550-fused-navigation-handoff.md)和[工程传输优化记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/14-r550-hybrid-3d-mapping-optimization.md)。


## 扩展：用 NPU 构建语义地图与动态目标轨迹 {#case6-npu-semantic-perception}

前面的几何地图回答空间是否被障碍物占据、机器人能否通过。当我们在地图上观察桌子、椅子和移动的人时，还需要类别、实物实例和连续位置。R550 的 M10P 提供二维扫描序列，Astra S 提供配准的彩色图像、深度图和相机内参。两者通过 ROS 2 时间戳和坐标变换关联到地图，昇腾 310B 的 NPU 为几何数据补充语义信息。

这一扩展的学习目标是根据输入合同、同数据集精度、实际延迟和整机资源决定启用哪些模型，并能利用 msProf 解释不同算力开发板的性能差异。

### 多传感器模型怎样产生语义信息 {#case6-npu-model-principles}

**RGB-D 语义与深度感知**

ESANet 采用 RGB-D 双编码器和多尺度特征融合，输出每个像素的物体类别，可结合深度投影到三维地图。SUNRGB-D 的 37 类模型使用 640×480 固定输入。EMSANet 采用 RGB-D 编码器和多任务解码器，在语义分割之外还输出实例中心、偏移、朝向及场景信息，使地图能够区分同类的不同实物。两者的全分辨率输入相同。

DFNet 接收 320×240 的 RGB 图像与深度图，利用深度补全网络恢复缺失深度，可用于观察近距离透明物体并生成辅助点云。

**二维激光雷达人员检测**

DROW3 使用二维激光扫描的局部距离窗口进行一维分类与回归，预测单帧人员候选的目标中心和置信度。DR-SPAAM 在局部窗口的基础上引入上一帧的记忆特征，输出连续人员候选以及供下一帧使用的时序状态，为外部跟踪器提供位置观测。

**三维点云语义分割**

PointNet 接收 4096 个点的 XYZ、RGB 及归一化位置特征，使用共享逐点网络与对称最大池化，输出 13 类室内点级语义。PointNet++ 进一步使用分层局部邻域采样、集合抽象和特征传播，将点云及 CPU 生成的几何张量作为输入，利用局部空间关系提高语义分割精度。

前面道路感知实验中的 ResNet18 使用 224×224 的 RGB 图像，通过残差网络提取特征，作为道路场景分类教学基线。

EMSANet 接收的是同步的 RGB 图像和深度图。网络先在图像平面完成语义与实例分割，再利用像素对应的实际深度 $z$ 和内参 $f_x,f_y,c_x,c_y$ 反投影：

$$
X=\frac{(u-c_x)z}{f_x},\qquad
Y=\frac{(v-c_y)z}{f_y},\qquad Z=z.
$$

由 TF 将反投影后的三维点变换到地图坐标，随后按语义类别和实例标签融合。实时彩色相机画面本身仍可显示，三维实物建模使用由真实深度得到的位置和空间范围。DR-SPAAM 的时序输出由外部关联过程生成短期轨迹 ID、速度与路径，检测候选仍需实际人员真值验证。

### 模型转换、固定输入测试及算子分析 {#case6-npu-conversion-and-profiling}

研究实验在 Ascend310B4（8T）和 Ascend310B1（20T）分别生成目标 SoC 对应的 OM。Python 3.9.25 的 `ascend` 环境加载 PyACL 与 CANN 8.0.0，ONNX 导出及参考模型工作在控制端或 GPU参考机 完成。PointNet++ 将最远点采样、球邻域和插值几何计算置于网络执行前，ATC 的两种早期 Gather 转换路径发生算子错误，第三种 GatherElements 路径通过。当前部署的 PointNet++ 接收 17 路输入，板端运行环境不需要 PyTorch。

最终已有 23 份经校验 OM（8T 11 份、20T 12 份），均成功执行并取得 msProf 算子级报告。两档 SoC 对同一 ONNX 分别编译。图中 OM 大小采用十进制 MB，— 表示该档位没有对应产物。所有图表均取自[完整模型实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)，图中数值按显示需要舍入，原始精度保存在该文档中。

固定输入推理分别计量包含主机输入输出拷贝的时间，以及预载输入后模型执行及同步的时间。两份初始 PointNet++ 基准采用 20 次预热及 200 次×3 组，其他固定基准采用 5 次预热及 20 次推理。这两种基准均未包含传感器获取、语义后处理、点云回投及显示。

![8T 与 20T 的 OM 文件大小及固定输入含拷贝推理延迟](./img6/npu-conversion-fixed.png){.case6-benchmark-chart}

*图13　OM 转换产物大小及固定输入含拷贝平均推理延迟。大小与延迟的色条量程分别为 150 MB 和 450 ms。*

msProf 均使用一次核验、5 次预热、20 次正式采集。图中的整网延迟为稳态迭代均值，AI CPU 任务耗时取 26 次采集的每迭代平均值。

![8T 与 20T 预载输入执行和 msProf 整网迭代延迟](./img6/npu-resident-msprof.png){.case6-benchmark-chart}

*图14　预载输入执行及同步耗时与 msProf 稳态迭代延迟对比。色条量程为 450 ms。*

仅三份 PointNet++ OM 实际使用 AI CPU，每次均执行 8 个 Expand 算子。AI CPU 任务平均累计耗时分别为 8T 的 26.031 ms、20T 的 49.249 ms 和独立 20T b6d4d 产物的 49.480 ms。其余 20 份模型未记录 AI CPU 任务。多数模型的主要耗时在 Conv2D、TransData 和 Cast，PointNet 主要耗时在 TransData 和 Conv2D。PointNet++ 两档均采用前述 GatherElements 转换路径，b6d4d 为独立的 20T 产物。

### 同一公开数据集的任务质量与速度 {#case6-npu-dataset-comparison}

语义分割使用类别平均交并比（mIoU），全景分割使用全景质量（PQ），雷达人员检测使用距离容差下的平均精度（AP），深度补全使用平均绝对误差（MAE）和均方根误差（RMSE）。这些指标必须在对应任务和相同数据集内比较。GPU参考机 服务器的 RTX 5090D 使用 ONNX Runtime CUDA 作为参考。各数据集的评价规模为 NYUv2 654 张、SUNRGB-D 5050 张、TransCG 23524 张、ClearGrasp real-test 113 张、JRDB 6920 帧、S3DIS Area 5 共 68 个房间（78589348 个原始点，65898 个 4096 点块）。ClearGrasp 使用最近邻预填充协议。

![8T、20T 和 5090D 在 RGB-D 分割、深度补全、人员检测及点云分割上的精度](./img6/npu-dataset-accuracy.png){.case6-benchmark-chart}

*图15　各感知任务的公开数据集精度与深度补全误差对比。色条长度按各组标示的量程绘制，精度越高越好，深度误差越低越好。*

各模型的推理延迟为逐样本含主机输入输出的平均值，CPU 前后处理另计。RGB-D 分割模型除 320×160 的 ESANet 外均采用 640×480 输入。

![8T、20T 和 5090D 全量数据集推理延迟](./img6/npu-dataset-latency.png){.case6-benchmark-chart}

*图16　公开数据集全量评价的逐样本平均推理延迟。色条量程为 450 ms。*

两种 8T/20T 的 PointNet++ 完整评价数据全部逐房间校验一致，点准确率一致；与 CUDA 的 mIoU 差约 0.0056 个百分点。PointNet 的 20T mIoU 较 CUDA 低约 0.3022 个百分点。8T 的 ESANet NYUv2 全分辨率 mIoU 为 50.3129%，将输入缩小到 320×160 后只有 20.8959%，单独追求低延迟会明显牺牲识别质量。

DFNet 的 ClearGrasp 无预填充协议中 20T 的 MAE 为 407.05 mm，CUDA 为 413.94 mm，采用最近邻预填充后才达到图中的误差范围。EMSANet NYUv2 实例中心固定张量与软件参考余弦相似度约为 0.454，20T force_fp32 复测未改善，尚无该精度变体完整数据集指标。SUNRGB-D 的 EMSANet 在 NPU 上取得全量的多任务质量结果，与 CUDA 的 mIoU 及 PQ 差约为 0.40 和 0.48 个百分点。ResNet18 的五类分类头尚无独立场景精度评测，模型执行性能只能用于评价推理延迟。

### 为什么理论算力与模型加速比不同 {#case6-npu-msprof-analysis}

20T 与 8T 的标称算力之比为 2.5，整网执行期间还包含向量计算、片内外数据搬运和任务同步。实际 msProf 的 8T/20T 对照显示，九组同配置模型在 20T 上加速 1.32～2.12 倍，而 PointNet++ 的两个 20T OM 均略慢。只有在相同模型、输入和任务形态下才能用这些比值讨论硬件效果。

![8T 与 20T 的 Conv2D 和 AI Vector 类任务耗时对比](./img6/npu-operator-time.png){.case6-benchmark-chart}

*图17　Conv2D 与 AI Vector 类任务耗时对比。色条量程为 225 ms。*

![BARRIER 累计耗时、整网占比及实际加速倍数](./img6/npu-barrier-speedup.png){.case6-benchmark-chart}

*图18　BARRIER 同步开销与整网实测加速比。四列色条量程分别为 30 ms、30 ms、30% 和 2.5 倍，虚线对应理论算力倍率 2.5。*

上述算子分析使用最后 20 次稳态迭代，任务持续时间按 msProf 设备时间线对齐。ResNet18 的 BARRIER 在两板均低于 0.001 ms。DROW3 的 Conv2D 实际加速约 2.77 倍，但 TransData 和 LeakyRelu 等限制了整网加速。PointNet 的主要耗时为 TransData，而 PointNet++ 的 8 个 Expand 由 AI CPU 执行，累计任务时间从 25.381 ms 增至 48.768 ms（20T b6d4d），抵消向量与卷积加速。

在 20T 的 DFNet 中，算子执行区间合计约 61.457 ms，实际迭代 83.168 ms，BARRIER 时间约为 21.525 ms，两板 BARRIER 次数均为 140。该差异位于设备任务链内部，与 CANN 针对该 SoC 的调度、固件及同步实现相关；香橙派 AIpro 当前 20T 固件是待验证的工程原因，单独的根因尚未通过控制变量实验确认。读者应结合 `op_summary` 和 `task_time`，区分算子持续时间、同步等待和整个迭代时间，不能简单把各类存在重叠的任务相加。

### 智能小车 8T 的最终模型选型 {#case6-npu-final-selection}

对于本案例的室内智能小车，主要任务是语义实物建模与人员轨迹展示，因此选择 EMSANet SUNRGB-D 640×480 与 DR-SPAAM 两种主要模型。二者按任务启用。几何建图及底盘控制继续使用雷达、深度相机、里程计、SLAM 与 Nav2 的已有链路。

EMSANet SUNRGB-D 提供语义、物体实例和朝向，PQ 为 49.7889%，适合语义实例建图。DR-SPAAM 在 JRDB 上取得 AP@0.5 m 84.8516%，连续观测适合关联人员轨迹。只需类别语义时，可切换至 ESANet SUNRGB-D，其 mIoU 为 48.1761%，逐样本推理约比 EMSANet 快 41.45 ms。只需单帧人体检测时可使用 DROW3，其 AP@0.5 m 为 82.8639%，推理约比 DR-SPAAM 快 63.0 ms。

DFNet 用于近距离透明目标深度补全，TransCG MAE 为 12.61 mm，适合低频或静止观察，预测点需保留来源。PointNet 用于三维点级语义教学及关键帧复核，单个 4096 点块耗时 42.465 ms。PointNet++ 的 mIoU 较 PointNet 提高 9.7071 个百分点，NPU 单块耗时 80.615 ms，且 CPU 几何预处理需要额外时间，适合静态关键帧及离线精细分割。ResNet18 用于独立道路静态图像教学，已完成转换和性能测试，当前分类头无独立场景准确率证据。

静态联调已在 8T/8 GB 实车上运行。RGB-D 相机采集分辨率为 320×240，预处理到模型固定分辨率，语义体素为 5 cm。两个推理工作进程各自执行 CPU 前后处理，使用同一 NPU 的共享执行锁，每种模型最多一个在途请求。目标频率为 EMSANet 0.5 Hz、DR-SPAAM 1 Hz，实测分别达到 0.493 Hz 和 0.969 Hz。65 秒联合感知实测 CPU 平均 49.46%、NPU AICore 抽样均值 27.83%、最低可用 RAM 4613 MiB。

**表20　实车静态联合感知的显示资源占用**

| 静态显示方式 | 平均 CPU（%） | 最低可用内存（MiB） |
| --- | ---: | ---: |
| Web 预览 | 50.56 | 4589 |
| 桌面 RViz2 | 55.26 | 4551 |
| ROSBoard | 61.40 | 4487 |
| ROSBoard + 实时 SLAM | 74.92 | 4415 |

前三种显示方式分别打开客户端进行 60 秒采样，最后一行为独立的 11 个间隔短时采样，显示内容和实时输入存在差异。推荐用 ROSBoard 查看教学中的语义地图、实时彩色画面、深度点云和雷达扫描，用 RViz2 做工程坐标和地图诊断。8T 在静态联合感知时留有内存余量；运行实时 SLAM 后 CPU 负载明显增加。整车同时运行全部导航与感知任务的资源上限、物体位置精度和人员轨迹精度尚待运动实测，后续根据延迟及控制周期按需启停其他模型。

### 静态语义地图操作与观察 {#case6-npu-static-slam}

实验模型使用授权资产清单中的固定版本。完整资产清单位于 `samples/case6/models/om_experiment_manifest.json`，教师须提供已获权使用的匹配档位 OM 并核对字节数和 SHA-256。公开道路感知下载入口当前主要提供 ResNet18，实验模型的公开分发授权和独立发布复现仍待完善。

静态实车联调须先完成传感器驱动和 ROS 2 Humble 环境准备，确认原导航与运动控制进程已经停止、小车停驱。由教师准备两份指定 8T 模型后检查：

```bash
cd ~/Ascend310B/samples/case6
sha256sum models/om/8T/emsanet_sunrgbd_480x640.om \
  models/om/8T/dr_spaam.om
```

对应 SHA-256 分别为 `ca9e61a16fbd9fd764108fcbdb6d5772eddeb8925a58339f3a7bea10e7418bf6` 与 `15f7fe517aec8b2640bb7d7260b0ad43a3cc3efb4b697d9706ae2712d9db13f9`。使用已通过静态实车联调的脚本启动一个新证据会话：

```bash
session=docs/evidence/8T/driver/nav/semantic-static-classroom
bash ros2/src/ascend_r550_navigation/semantic_static_start.sh "$session"
bash ros2/src/ascend_r550_navigation/rosboard_live_slam_start.sh "$session"
bash ros2/src/ascend_r550_navigation/rosboard_static_start.sh "$session"
```

这组脚本仅在小车静止期间启动传感器、NPU 感知、实时 SLAM 以及回环 Web 服务，并在会话目录写入进程 PID 和日志。电脑通过 SSH 转发端口 8888 至本地 18888 后，浏览器打开回环地址，选中 `/perception/semantic_slam_map`、`/camera/color/image_raw`、`/perception/depth_points` 和 `/scan`。实时地图从空地图生成，每次停驱联调只观察当前位置附近的雷达可见范围。查看地图上的物体实例、人员候选位置和轨迹，记录标签抖动、错误人员候选和遮挡情况。结束实验时根据会话的 PID 文件核对并停止相应静态进程，再进行其他导航任务。

教师应指导学生分别记录公开数据集精度、推理延迟以及实车话题频率、资源占用和物体位置误差，并解释为什么显示中的人员候选数不能作为真实人数。完整的模型校验值、各轮实测结果及原始报告索引见[模型测试与选型记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)和[实车语义建图记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/22-r550-semantic-mapping-and-dynamic-tracking.md)。

## 对比练习 {#src-experiment-case6-h34}

对比课堂直道图和一张有弯道或阴影的道路图。为每张图记录左右车道线是否找到、叠加线与实际标线是否重合，以及报告显示的分类后端。挑一个失败例说明最可能的原因，再只调整一个车道线参数，用同样两张图复查。
