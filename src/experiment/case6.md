# 案例 6：智能小车

## 小车怎样从一张图理解道路 {#src-experiment-case6-h1}

小车需要从图像里找出可见的车道标线，也需要判断画面属于哪一类道路场景。两项任务的输入相同，处理方法不同。本实验在昇腾 310B 上上传静态道路图，观察车道叠加图和场景分类报告。准备开发板、浏览器和一张测试图即可完成首次操作，无需底盘、电机或摄像头。

实验结束后，你应能解释 CPU 和 NPU 各自做什么、用页面确认本次推理后端，并判断一张图上的车道线失败发生在哪个环节。页面输出仅用于课堂观察。

![整车视觉感知系统的输入、处理与输出](img6/perception-architecture.png){#fig:case6-perception-architecture width=540px .center}

*图1　道路图像在 CPU 上提取车道线，在场景分类支路上执行 ResNet18。*

## 车道线检测和场景分类原理 {#src-experiment-case6-h9}

### 用边缘和直线找车道标线 {#src-experiment-case6-h11}

OpenCV 先将图像转成灰度并用高斯滤波抑制噪声，再用 Canny 找到亮度变化明显的边缘。感兴趣区域（ROI）默认保留画面底部 40% 的全宽矩形。概率 Hough 变换从这些边缘找线段，程序按斜率分左右，并用线段长度加权拟合。两侧都找到时，页面会绘出标线和两线之间的绿色区域。

![OpenCV车道线检测和叠加流程](img6/lane-detection.png){#fig:case6-lane-detection width=540px .center}

*图2　从边缘检测到左右车道线叠加。*

这一支路完全在 CPU 上运行，适合看得清标线的直道路面。弯道、阴影、磨损标线和路边的长直物体都可能造成漏检或误检。

### 用 ResNet18 输出场景类别 {#src-experiment-case6-h12}

ResNet18 将图像特征变为五类场景的分数。类别顺序由代码定义，依次为高速公路、城市道路、交叉路口、停车场和隧道。模型输入为经过 ImageNet 归一化的 `1 × 3 × 224 × 224` 张量。程序可用 NPU 运行 OM，也可在 NPU 初始化失败时用 PyTorch 在 CPU 上运行。

![ResNet18场景分类的预处理、后端选择及输出](img6/scene-classification.png){#fig:case6-scene-classification width=540px .center}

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

1. 在同一终端运行 `python app.py`。在电脑另开终端，把 `<开发板IP>` 换成实际地址，运行 `ssh -N -L 7860:127.0.0.1:7860 HwHiAiUser@<开发板IP>` 并保持连接。浏览器打开 `http://127.0.0.1:7860`。在开发板本机浏览时可跳过 SSH 转发。
2. 在「道路感知」页签的「输入道路图像」上传[课堂测试图](img6/lane-demo-input.png)。这是一张只有两条清晰标线的合成图，用于检查处理流程。
3. 上传后会自动处理。需要重跑时点「开始感知」。在「车道线检测结果」观察左右标线和绿色填充，在「感知结果」确认出现车道线状态和场景分类分数。合成图没有真实道路类别。
4. 切换到「系统信息」，点「刷新」，核对显示的后端。如果显示 `CPU (PyTorch)`，仍可检查页面和车道线处理，但应回到启动终端查看 ACL 或 OM 的初始化日志。要确认 NPU 运行，系统信息应显示 NPU，且上传后的感知报告应成功返回并标出 NPU 后端。
5. 实验结束后，在启动终端按 `Ctrl+C` 停止服务。

![智能小车 Gradio 道路感知页面](img6/board-8t-ui.png)

*图4　道路感知的页面布局。上传后在右侧读报告，在下方读车道线叠加图。*

### 用结果定位问题 {#src-experiment-case6-h26}

- 页面打不开时，先确认启动命令仍在运行，再核对开发板 IP 和端口。
- 页面打开却显示 CPU 时，分别确认 `import acl`、OM 文件和 SoC，然后看初始化日志。
- 清晰标线图有输出，换成弯道图后只找到一侧时，先比较两张图在矩形 ROI 内的标线形状，再考虑调 `CANNY_LOW/HIGH` 或 `HOUGH_THRESHOLD`。一次只改一项，重启后用同两张图复查。
- 基线模型的分类分数变化大时，先确认是否使用训练权重。提高分数阈值无法补足训练和独立验证。

## 板端实测记录 {#src-experiment-case6-board-evidence}

### 双板启动

| 检查项 | 8T | 20T |
| --- | --- | --- |
| SoC | `Ascend310B4` | `Ascend310B1` |
| CANN / 驱动 / Python | 8.0.0 / 25.2.0 / 3.9.2 | 8.0.0 / 25.2.0 / 3.9.2 |
| Gradio 启动与首页 HTTP | 成功，200 | 成功，200 |
| 启动时下载 ResNet18 CPU 权重 | 成功 | 成功 |

表中 Python 是当次记录所用版本。两块板当时均显示 `Health: Alarm`，启动结果按实际 HTTP 响应记录。该轮检查没有上传道路图像，证据覆盖服务启动和页面打开。原登记的两张截图内容相同，图4保留一张作操作示意。

### NPU 分类记录

使用[同一版程序](https://github.com/zhouxzh/Ascend310B/tree/b6d6bb8da28e280917afccea116650dc19574546/samples/case6)和各自的原生 OM 再做一次检查，8T 与 20T 都将测试图送入 NPU 完成分类。复测使用 `ascend` 环境和 Python 3.9.25。早期环境矩阵中 8T 与 CANN 8 的组合曾标为待复测，阅读时要区分这两次记录。默认模型的五类分类头未经训练，现有记录未提供可用于比较两块板的同条件推理时延或场景准确率。 [环境矩阵](https://github.com/zhouxzh/Ascend310B/blob/main/docs/release/environment-matrix.md) · [验收步骤与限制](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/09-validation-and-limitations.md)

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

## 扩展：R550 底盘怎样获得车身位置 {#case6-r550}

道路图片能显示车道线，却不能单独告诉机器人车轮走了多远。R550 的 ROS 2 程序用轮式里程计估计位移，用 IMU 观察转动，再结合激光雷达扫描与地图估计位置。Gradio 页面独立运行，分类标签和车道线都不会发送给电机。

阅读[底盘与导航记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/06-r550-chassis-driver.md)，分别找出里程计与激光雷达提供的数据。原车直行目标为 8 cm，里程计记录约 11.4 cm。这个差异提醒我们，目标值和传感器估计值都不能替代独立测得的实际位移。本次双板分类测试没有驱动底盘。

## 扩展：纯激光雷达自动建图与低矮障碍盲区 {#case6-lidar-mapping}

2026-12-18，我们用 Orange Pi AI Pro 8T（Ascend310B4 / 8T，ROS 2 Humble）在房间里运行了一轮自主探索。底盘由轮式里程计、IMU 和 M10P 二维激光雷达定位；深度相机没有启动，也没有参与建图。这里的“纯激光雷达”是指**外部障碍感知只有激光雷达**，不是说建图不需要里程计和 IMU。

![本次保存的纯激光雷达房间地图](img6/pure-lidar-map.png){#fig:case6-pure-lidar-map width=540px .center}

*图4　2026-12-18 人工暂停时的房间占栅地图。白色为空闲，黑色为占用，灰色为未知。本图已知格只占 39.12%，不是全屋覆盖地图。*

这次保存的地图是 284 × 219 格、分辨率约 0.04 m，共有 24328 个已知格（39.12%）、37868 个未知格。会话 `20261218-214657-native` 连续到达 5 个导航目标，没有目标失败、驱动撤使能或 TF 外推异常；操作者随后用 `native_room.py --stop` 人工暂停并保存地图。地图统计、保存口径和限制见[纯激光雷达建图实测](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/08-r550-pure-lidar-mapping.md)。

### 自动建图链路里的模块 {#case6-lidar-map-stack}

| 模块 | 本次承担的功能 |
| --- | --- |
| SLAM Toolbox | 在线异步建图，Ceres 求解；把 `/scan`、`map → odom_combined`、`odom_combined → base_footprint` 串成地图坐标链 |
| EKF（robot_localization） | 25 Hz、二维模式，只融合 `/odom` 的线速度和 `/nav_imu` 的偏航角速度 |
| 全局规划器 | `planner_server` 加载 `SmacPlannerHybrid`，输出满足最小转弯半径的全局路径 |
| 控制器 | `RegulatedPurePursuitController` 沿路径给出线速度和角速度，并按弯道、障碍距离与碰撞预测降速 |
| 速度平滑器 | 限制前进、倒车和偏航速度及加减速度，速度命令超时 0.2 s |
| 碰撞监控器 | 当前只保留方向性的 `FootprintApproach`：用局部代价地图足迹沿运动方向预测 3 s 碰撞 |
| 行为树 | 1 Hz 重规划、10 s 进度检查；恢复时等待 5 s、倒车 0.30 m、清除局部和全局代价地图 |
| 探索器 | 固定提交的 `explore_lite` 加选点补丁；把边界上的已知空闲点作为观测目标，没有可用观测点时报告暂停 |
| 底盘驱动 | 串口独占、唯一上游、速度/电压/陀螺/雷达新鲜度检查；撤销使能、命令超时或链路故障时写零速 |

### SmacPlannerHybrid 规划器的能力 {#case6-lidar-map-planner}

Nav2 的 `nav2_smac_planner` 包提供三个插件：`SmacPlannerHybrid`（Hybrid-A\*）、`SmacPlanner2D`（网格 A\*）和 `SmacPlannerLattice`（状态格）。本案例只使用 `SmacPlannerHybrid`。[官方说明](https://github.com/ros-navigation/navigation2/blob/humble/nav2_smac_planner/README.md)列出的能力及其在本案例的启用情况如下。

| 规划器能力 | 本案例的取值或状态 |
| --- | --- |
| **带朝向的搜索** | 在 `(x, y, θ)` 状态空间做 Hybrid-A\*，输出带位姿的路径；`angle_quantization_bins` 设为 72 |
| **运动模型选择** | `DUBIN` 只允许前进圆弧，`REEDS_SHEPP` 允许前进和倒车弧线/直线。最终使用 `REEDS_SHEPP`；`DUBIN` 在起点处没有可行路径，已回退 |
| **运动学可行性** | `minimum_turning_radius: 0.40 m`；`reverse_penalty: 10.0` 提高倒车代价，让规划器优先前进转向，但狭窄处仍允许倒车 |
| **足迹碰撞检查** | 使用非圆形机器人足迹、代价地图、`allow_unknown: false`；`tolerance: 0.40 m` 允许在目标附近取最近可行路径 |
| **代价感知搜索** | 支持成本、非直线、换向、倒车、回看等惩罚项，让路径绕开高代价区域；本案例只显式调大了倒车惩罚 |
| **搜索加速** | 支持解析扩展、运动模型查找表、多分辨率搜索/地图降采样、障碍启发式缓存。本案例启用解析扩展（最大 2.0 m）和 3.0 m 查找表，最大规划时间 2.0 s，未启用降采样 |
| **路径平滑** | 自带平滑器可用；本案例设 `smooth_path: false`，由 RPP 控制器跟随搜索得到的路径 |
| **输出与恢复** | 只负责全局路径；重规划频率、目标容差、恢复等待/倒车、清代价地图由 Nav2 的 `planner_server`、行为树和参数共同控制 |

### 今天调试后落地的程序修改 {#case6-lidar-map-debug}

| 本次修改 | 解决的问题 |
| --- | --- |
| 修正过期/失败位姿的哨兵 | Humble 的默认四元数 `w=1` 会让旧判断失效，机器人在 TF 失败时会被当成位于地图原点。现在 `empty_pose.w=0`，日志出现 `Skipping stale frontier pose` 时跳过选点 |
| 修正换向保护 | 发出非零命令后立即作废“静止”计数，必须重新收到零速反馈才能倒车，避免首帧反馈前直接正转 → 反转 |
| 修正串口部分写 | 失败时保存未完成帧的偏移，先补完当前帧再发零速，避免从帧头重发造成下位机失步 |
| 检查驱动退出码 | `native_room.py` 不再忽略“零速未确认”的失败返回；子进程超时后有终止和强制结束兜底 |
| 限定传感器与启动条件 | 扫描年龄统一按消息头时间戳计算；空 axis（悬空）模式陀螺阈值改为 1.65 rad/s；IMU 启动检查等待连续 60 帧稳定数据 |
| 撤掉全向 `BodyStop`，保留方向性 `FootprintApproach` | 全向停车会被侧前方回波触发，同时又会挡住恢复动作 `BackUp`，导致“停下就再也起不来”。代价地图碰撞检查、RPP 碰撞预测和驱动保护仍保留 |
| 放宽 TF 容忍并降低 SLAM 负载 | TF 容忍度提高到 2 s、`failure_tolerance` 提高到 2.5 s、控制器降到 10 Hz；SLAM 最小时间间隔 0.5 s、最小位移 0.06 m、地图更新 4 s |
| 修正探索目标朝向 | 新目标朝向观测点；但为了通过窄角，RPP 仍允许倒车（`allow_reversing: true`），原地旋转仍关闭（`use_rotate_to_heading: false`）。当前实测有倒车弧线，不是“只前进”的规划器 |

### 纯激光雷达方案看不到什么 {#case6-lidar-map-limits}

- **低矮障碍物**：本次纯雷达建图试验的扫描平面约高 0.15 m。更换开发板并将雷达重新安装到顶层后，扫描平面提高至 0.220 m。鞋、拖鞋、袜子、线缆、门槛、玩具和宠物低于扫描平面且没有轮廓穿过该平面时，不会产生激光回波；地图不会标记它们，碰撞监控器也看不到。这是本方案最重要的安全边界。
- **透明、反光和细薄物体**：玻璃门、镜子、黑色低反射表面、细椅脚和网状物可能漏检或产生多径回波。
- **高度与语义缺失**：地图只有占用/空闲/未知三态二维栅格；没有桌面高度、悬空物、台阶、坑洞等三维信息，也不能识别人或动物。
- **动态障碍**：不能预测行人或宠物轨迹；当前只保留方向性足迹预测，操作者必须能立即切断驱动。
- **覆盖不等于完成**：未知格（灰色）不能当成空闲；39.12% 的已知格只是人工暂停时的部分地图，探索器没有报告 `exploration_complete`。
- **定位依赖里程计和 IMU**：轮子打滑、碰撞、陀螺异常和 SLAM 求解延迟都会影响地图；本次调试中的多次目标失败就来自 TF 延迟。
- **深度相机需要配套工作**：启动深度相机不会自动获得低矮障碍保护；还要标定内参和与雷达的外参、做时间同步与盲区融合。相机本身也受视野、光照和透明/黑色表面影响。

在无人看管、有人或宠物走动、地面有低矮杂物、楼梯或跌落风险的场景中，不能只靠这套纯激光雷达方案保证安全。

## 扩展：RGB-D 感知与 ROS 2 图像通信 {#case6-rgbd-dds}

使用 Orbbec Astra S 短距离结构光相机补充二维激光雷达的高度信息。相机在 ROS 2 Humble 中发布 640×480 的 RGB 图像和 16 位毫米深度图，点云则由深度图及相机内参计算。先在 RViz2 中观察图像与点云，再考虑将深度感知接入导航。

### 深度相机的原理与选型 {#case6-rgbd-camera-selection}

普通 RGB 摄像头记录每个像素的颜色，深度相机还测量视野中物体表面的距离。RGB-D 相机同时提供彩色图和深度图，配合相机内参即可把图像中的像素还原到三维空间。对于智能小车，深度相机可用于补充二维雷达的高度信息，并为物体定位、空间检测和三维地图提供数据。

常见深度测量方案有三类：

| 技术 | 工作原理 | 主要使用条件 |
| --- | --- | --- |
| 结构光 | 向物体投射已知红外图案，利用图案的变化计算距离 | 适合室内近距离测量；强环境红外光可能影响结果 |
| 双目立体视觉 | 匹配左右两个图像的对应像素，利用视差恢复深度；主动双目额外投射红外纹理 | 依赖图像匹配质量、基线和光照条件 |
| 飞行时间（ToF） | 测量发射光与接收反射光之间的飞行时间或相位变化 | 可用于无明显纹理表面，但受反射率、多路径干扰等因素影响 |

对于经过校正的双目相机，深度 `Z = fB/d`，其中 `f` 为焦距（像素），`B` 为两镜头基线，`d` 为左右图像的像素视差。基线和内参影响测距范围与精度。

以下型号覆盖常见深度测量技术。表中数据为厂家规格，不同分辨率、光照、物体反射率和运行模式可能改变有效测距范围。除 Astra S 外，本案例尚未进行其余型号的 310B 实车兼容性测试。

| 代表型号 | 深度技术与标称能力 | ROS 2 / SDK 接入 | 适合的实验 |
| --- | --- | --- | --- |
| Orbbec Astra S | 结构光，0.4～2 m，640×480@30 FPS，USB 2.0 | OpenNI2、`astra_camera` | 室内近距测量。本案例已实测 [厂商规格](https://www.orbbec.com/products/structured-light-camera/astra-series/) |
| Orbbec Gemini 2 | 主动红外双目，0.15～10 m，1280×800@30 FPS，含 IMU，USB 3.0 | Orbbec SDK、[OrbbecSDK_ROS2](https://github.com/orbbec/OrbbecSDK_ROS2) | 室内外过渡场景、机器人障碍感知 [厂商规格](https://www.orbbec.com/products/structured-light-camera/gemini-2/) |
| RealSense D435i | 主动双目，约 0.2 m 至超过 3 m，最高 1280×720，含 IMU | librealsense、[realsense2_camera](https://github.com/IntelRealSense/realsense-ros) | 近中距离 RGB-D 定位、视觉与 IMU 融合 [厂商规格](https://www.realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf) |
| RealSense D455 | 较大基线的主动双目，约 0.4 m 至超过 6 m，最高 1280×720，含 IMU | librealsense、[realsense2_camera](https://github.com/IntelRealSense/realsense-ros) | 较远距离测量和三维感知 [厂商规格](https://www.realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf) |
| Orbbec Femto Bolt | ToF，多模式约 0.25～5.46 m；640×576@30 FPS 或 1024×1024@15 FPS，USB 3.2 | Orbbec SDK、`OrbbecSDK_ROS2` | 比较 ToF 与双目深度、宽视野室内感知 [厂商规格](https://www.orbbec.com/products/tof-camera/femto-bolt/) |
| Luxonis OAK-D Lite | 被动双目，含设备侧 RVC2 视觉处理器，可输出立体深度，USB 2/3 | DepthAI、[depthai_ros_driver](https://github.com/luxonis/depthai-ros) | 对比相机侧视觉计算与昇腾板端计算 [厂商规格](https://docs.luxonis.com/hardware/products/oak-d-lite) |

选型时还应核对近距离盲区、视场、功耗、供电、USB 带宽和 ROS 2 Humble 驱动版本。不同相机的 Linux ARM64 SDK 与固件适配条件可能不同。后续接入其他型号时，可复用 RGB、深度、`CameraInfo`、`PointCloud2` 和 TF 的测量流程，并在昇腾 310B 上分别验证相机采集和 NPU 推理。

### Astra S 驱动接入 {#case6-rgbd-driver}

本案例使用 Ubuntu 22.04、ROS 2 Humble 和 [ros2_astra_camera](https://github.com/ar-robotics/ros2_astra_camera/commit/4589ff05de252d3f15cfceea16df678daad7c922) 的 ARM64 OpenNI2 驱动。首先执行 `lsusb -d 2bc5:0402` 确认相机已被识别，然后安装 ROS 2 系统依赖、配置 USB 访问权限，并在独立 ROS 工作空间编译 `astra_camera_msgs` 与 `astra_camera`。

启动驱动后，应重点认识以下原始话题：

| 话题 | 消息类型与含义 |
| --- | --- |
| `/camera/color/image_raw` | `sensor_msgs/Image`，RGB 彩色图 |
| `/camera/depth/image_raw` | `sensor_msgs/Image`，本设备为 16UC1 毫米深度 |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo`，深度相机内参 |
| `/camera/depth/points` | `sensor_msgs/PointCloud2`，XYZ 完整点云，按需启用 |

在开发板上使用 `ros2 topic list`、`ros2 topic info` 和 `ros2 topic hz` 检查话题。测量深度时还要使用已知距离的靶标核对实际单位、有效范围和误差。完整的换板安装命令与故障处理见 [Astra S 工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

### 从板端采集到桌面订阅 {#case6-rgbd-transport}

两种远程显示方式的区别在于数据如何到达电脑。SSH 转发需要额外序列化、压缩、解压和重新发布消息。ROS 2 原生 DDS 单播则让 Docker 中的 RViz2 直接订阅开发板上的话题。

```mermaid
flowchart LR
    A["Astra S 相机"] --> B["ROS 2 相机驱动"]
    B --> C["image_transport 压缩 RGB 和深度"]
    B --> D["image_proc 降采样"]
    D --> E["depth_image_proc 生成预览点云"]
    C --> F["DDS 单播"]
    E --> F
    F --> G["Docker RViz2"]
```

RGB 与深度预览使用 JPEG 和 compressedDepth 传输，图像分辨率均保持 640×480。预览点云由降采样后的深度图及同步的相机内参生成。初次采用横纵各 4 倍降采样，网络继续优化后采用横纵各 8 倍降采样，预览点云为 80×60。原始深度图保持完整，可在昇腾 310B 板端进行计算；需要完整 XYZ 点云时可启用对应组件。

ROS 域采用 78，两端配置 Cyclone DDS 静态对等地址和单播端口，并为 Docker 映射 UDP 端口 26910～26929。配置和启动脚本位于 [astra_preview](https://github.com/zhouxzh/Ascend310B/tree/main/samples/case6/ros2/astra_preview)。在不同局域网部署时，应将示例 IP 修改为实际板卡和电脑地址。

### 两种显示方式的实测对比 {#case6-rgbd-benchmark}

同一块 Ascend310B4 / 8T 板通过 Wi-Fi 连接电脑，桌面订阅端接收频率如下。两组 DDS 配置均使用单客户端 18 秒采样。

| 数据 | SSH 转发（Hz） | 初次 DDS（Hz） | DDS 继续优化（Hz） |
| --- | ---: | ---: | ---: |
| RGB 图像 | 1.63 | 9.49 | 15.03 |
| 深度图像 | 1.87 | 16.75 | 13.70 |
| 点云 | 1.29 | 3.92 | 16.20 |

继续优化时将 JPEG 质量从 95 改为 75（启动时生效），将 DDS 最大 UDP 载荷限制为 1300 B，并将点云预览改为 80×60。RGB 和深度图像的每帧平均载荷分别约为 44 KB 和 56 KB，点云为 76.8 KB。点云接收频率由 3.92 Hz 提高至 16.20 Hz，RGB 则由 9.49 Hz 提高至 15.03 Hz，深度图像接收频率略有下降。

RViz2 三维视口的实际 OpenGL 缓冲区交换频率在优化前为 31.05 FPS，优化后为 31.26 FPS。这与图像或点云的接收频率有区别，渲染循环可以重复绘制最近的数据。

局域网测试中，板端到 Docker 的 TCP 接收吞吐为 44.84 Mbps，UDP 以 25 Mbps 和 50 Mbps 发送时分别产生 2.29% 和 8.47% 的丢包。对于需要在昇腾 310B 上完成计算的边缘系统，可将网络预览降采样，板端仍使用完整分辨率的 RGB-D 数据开展感知和导航实验。深度图与激光雷达融合前还需要相机标定、TF 外参和时间同步。

## 扩展：从深度图到单一分辨率三维地图 {#case6-rgbd-mapping-dataflow}

上一节测试了相机图像怎样传到电脑。本节将所有三维建图计算放在昇腾 310B，电脑仅使用 RViz2 显示板端输出。学生需要观察从深度图到点云、体素和导航的整个数据处理过程，理解为什么采集分辨率、点云密度、地图分辨率及传输频率是不同参数。

### 计算原始深度数据量 {#case6-depth-frame-size}

Astra S 在相机内部计算深度，通过 USB 向开发板输出 `16UC1` 图像，即每个像素使用 16 位无符号整数表示深度。本案例的深度单位为毫米，例如数值 800 表示约 0.8 m，无效像素按驱动定义处理。

只考虑原始像素，宽度 $W$、高度 $H$、每秒 $f$ 帧的深度图，单帧大小为 $B=W\times H\times 2$，数据速率为 $Bf$。

| 深度分辨率 | 像素数 | 原始单帧大小 | 按 30 Hz 计算的数据量 |
| --- | ---: | ---: | ---: |
| 640×480 | 307200 | 614400 B | 18.432 MB/s，147.456 Mbit/s |
| 320×240 | 76800 | 153600 B | 4.608 MB/s，36.864 Mbit/s |

这是按 16 位图像格式和设备配置帧率计算的载荷，不含 ROS 消息头及协议开销。将横纵各减半，原始像素量降为四分之一。学生应验证实际话题帧率，因为设备的配置帧率与应用侧接收频率可能不同。

前面测得板端到电脑 Docker 的 TCP 吞吐为 44.84 Mbit/s。如果按 30 Hz 原封不动地传输 640×480 深度图，单是深度像素的理论数据率已超过本次链路吞吐。这样的数据适合先在板端处理，再按 RViz2 的显示需求发送必要的数据。

### 深度图、点云和体素之间的关系 {#case6-depth-to-point-cloud}

设深度图中像素坐标为 $(u,v)$，把实际深度换成米 $Z$，结合深度相机内参 $f_x,f_y,c_x,c_y$，得到相机光学坐标系中的点：

$$
(X,Y,Z)=\left(\frac{(u-c_x)Z}{f_x},\frac{(v-c_y)Z}{f_y},Z\right)
$$

板端真实使用的点云消息 `sensor_msgs/PointCloud2` 中，已有预览实测每个采样位置占 16 B（包含 XYZ 坐标及布局填充）。将深度图展开为三维坐标后，每个采样位置的数据量从 2 B 变为 16 B。320×240 原始深度图的不同处理方式对应以下数据量。

| 点云分辨率 | 降采样方式 | 每帧采样位置 | 理论每帧点云载荷 |
| --- | --- | ---: | ---: |
| 320×240 | 原始像素投影 | 76800 | 1228800 B |
| 160×120 | 横纵各 2 倍 | 19200 | 307200 B |
| 80×60 | 横纵各 4 倍 | 4800 | 76800 B |

实际有效点数还取决于深度有效范围及反射情况。导航选择 80×60 点云，较少的点能减少板端投影、碰撞检查和地图更新的工作量。若以配置的 8 Hz 计算，80×60 点云载荷为 4.92 Mbit/s；完整 320×240 点云则达到 78.64 Mbit/s。这些是根据消息布局计算的载荷，不能直接当作网络实测速率。

OctoMap 进一步将点云融合为三维占用空间。本节从已经验证的 5 cm 三维体素分辨率出发，再进行 2.5 cm 对照，每轮都只运行一套板端三维地图。5 cm 指最小体素边长，因此墙、桌椅边缘和细小结构在显示时会呈现方块状。点云降采样也可能减少细小物体的可见点。这两项是本案例三维地图细节的明确影响因素，相机测距精度、标定及 TF 误差仍需要用实物分别验证。

二维 SLAM 另有 4 cm 的平面占用栅格，供全局导航使用。二维地图与三维地图承担不同的数据任务，三维建图全程使用同一套 5 cm OctoMap。

### 昇腾 310B 处理哪些数据 {#case6-board-only-mapping}

```mermaid
flowchart LR
    A["Astra S 320×240 深度图"] --> B["板端降采样 80×60 XYZ 点云"]
    B --> C["局部代价地图与碰撞监控"]
    B --> D["板端 OctoMap 5 cm"]
    E["M10P 激光扫描、里程计、IMU"] --> F["板端 SLAM：4 cm 二维图及 TF"]
    D --> G["融合二维地图"]
    F --> G
    G --> H["Nav2 / explore_lite / 自动返航"]
    D --> I["SSH 数据转发"]
    G --> I
    B --> I
    F --> I
    I --> J["电脑 Docker RViz2 显示"]
```

| 处理步骤 | 位置 | 数据及参数 |
| --- | --- | --- |
| 接收深度图和相机内参 | 310B | 320×240@30 Hz（采集配置） |
| 计算导航点云 | 310B | 80×60，导航支路配置 8 Hz |
| 定位及二维建图 | 310B | SLAM Toolbox，4 cm 栅格 |
| 三维体素建图 | 310B | 单一 2.5 cm OctoMap，5 cm 为对照基线；障碍记忆支路配置 0.5 Hz |
| 路径规划、避障与控制 | 310B | Nav2、explore_lite 与底盘驱动 |
| 可视化 | 电脑 | 接收并显示板端已经生成的地图、点云、扫描及 TF |

三维占用图的二维投影与 SLAM 原始地图合并，供全局规划器和探索器使用。原始激光和深度点云继续参与实时障碍更新，局部移动窗口中的体素层用于保留近处三维障碍观测。电脑 Docker 不启动第二个 OctoMap 服务器，显示的是板端已经完成的三维地图。这条链路体现了边缘设备独立计算，同时使学生可以从传感器数据一路追踪到导航与显示结果。

### 单分辨率的体素精度对照实验 {#case6-single-resolution-voxel-comparison}

保持相同的 320×240 深度图、80×60 点云和 RViz2 转发配置，在同一台昇腾 310B 8T、同一静止环境分别运行 5 cm 和 2.5 cm 的单套 OctoMap。每轮禁电建图，节点启动后采样 60 秒，板端完成地图计算，电脑仅显示。两轮都成功保存地图，底盘没有非零速度写出。

| 实测指标 | 5 cm 体素 | 2.5 cm 体素 |
| --- | ---: | ---: |
| 相机生成点云频率 | 29.78 Hz | 29.80 Hz |
| 导航点云频率 | 6.99 Hz | 6.95 Hz |
| OctoMap 输入频率 | 0.478 Hz | 0.486 Hz |
| OctoMap 平均 CPU | 3.56% | 10.48% |
| 占用体素显示快照 | 236 | 761（760 个 2.5 cm、1 个 5 cm 父体素） |
| 三维八叉树节点数 | 5652 | 36124 |
| 保存的三维地图大小 | 2492 B | 10888 B |
| 板端无线平均发送速率 | 1.183 Mbit/s | 1.221 Mbit/s |

CPU 的 100% 对应一个逻辑核。体素边长减半使 OctoMap CPU 增加约 6.92 个百分点，而实际点云频率几乎不变。最终三维地图文件约为原来的 4.37 倍，无线平均发送速率只增加约 3.2%。八叉树可将占用情况一致的子体素剪枝成较大的父体素，所以 2.5 cm 地图的显示标记中还出现了一个 5 cm 父体素。这仍是一棵八叉树。在本轮静止场景下，2.5 cm 体素可以显示更细的占用结构，增加的板端计算负担仍然较小，故选取 2.5 cm 作为本节精细建图实验的单一分辨率。

2.5 cm 描述体素空间大小，实际测距精度还受原始深度误差、采样和定位影响。两轮是在相同静止场景独立采集的点云，没有用已知尺寸目标测量真实几何误差。静止比较用于选择体素分辨率，连续运动和返航通过下面的独立实车实验验收。

### 单分辨率建图的实车结果 {#case6-single-resolution-results}

2026 年 12 月 19 日在同一 8T 设备上完成两轮板端独立建图、五目标自主探索和返航，均采用 5 cm 板端 OctoMap 和 4 cm SLAM 栅格，电脑端使用标准 RViz2 观察。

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

在 20:34 的非高清融合导航短时观察中，板端 SLAM 的 CPU 读数约 6.0%～18.5%，5 cm OctoMap 约 4.7%～5.5%，相机及点云组件约 28%、SSH 转发约 28%。CPU 的 100% 表示占用一个逻辑核心。此次观察显示三维建图本身、点云生成及数据转发是不同的计算开销来源，其中转发消耗值得关注。由于这些读数仅来自 `ps` 与一次 3 秒 `top` 采样，不能由此推断修改分辨率后整板 CPU 会下降多少。

随后采用 2.5 cm 单一板端 OctoMap 完成了 5 m 范围内五目标自主探索、自动返航及地图保存。最终返航位置估计误差为 0.153 m，融合二维地图已知面积 43.72 m²，三维地图文件 131099 B，程序退出码为 0。运动建图期间 654 个资源样本显示 OctoMap 平均 CPU 为 21.94%、P95 为 47.96%，板端可用内存最低 5682.86 MiB，无线平均发送速率 1.830 Mbit/s。实车运行期间有三次底盘保护恢复及三次导航目标失败后的重新规划，最后完成全部任务。相比静止实验，随着空间探索与八叉树规模增长，计算负载也随之增加。2.5 cm 是本节正式建图分辨率。

![Docker RViz2 显示最终融合二维地图、2.5 cm 三维占用体素、R550 模型及连续运动轨迹](img6/r550-fused-25mm-trace-rviz.png){#fig:case6-fused-25mm-rviz width=680px .center}

蓝色体素展示深度相机所观察到的空间障碍，平面栅格由激光雷达 SLAM 与深度障碍记忆生成，橙线为 TF 记录的探索轨迹，粉线为返航轨迹。机器人模型使用最终记录的返航位置和姿态。

### 纯雷达与深度融合导航的对照 {#case6-lidar-rgbd-comparison}

同一台 8T 开发板从相近的原点和朝向分别执行 5 m 范围五目标探索。两种模式均使用 Nav2、SLAM Toolbox、轮式里程计、IMU 和相同的历史经过点返航策略，融合模式另外将 Astra S 深度信息加入局部代价地图与全局障碍记忆，并建立 2.5 cm OctoMap。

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

![两种模式使用相同返航方法的二维地图与实际运动轨迹](img6/r550-navigation-trajectory-comparison.png){#fig:case6-navigation-map-comparison width=760px .center}

纯雷达首次回程在障碍附近出现进退恢复超时，最终停于距起点 1.978 m 处。利用实际探索轨迹选择经过点，再交由 Nav2 规划返航，优化后两种模式均返回起点。图中蓝色和紫色曲线分别标出地图坐标 TF 记录的探索与返航轨迹，纯雷达记录 622 个位姿，融合记录 1458 个位姿。融合在最后一个返航目标发生一次底盘保护，程序完成取消、恢复及重新规划后成功返航。融合模式观察到更多占用格，选择了不同的探索区域，生成的历史经过点也更多。其本轮任务时间受到路径长度、局部规划恢复和 TF 时间同步影响；两种模式同用返航策略，可以比较系统工作流表现，实际测距精度仍需用独立标定实验评价。

深度相机补充了单层雷达扫描高度以外的障碍信息，并让系统能够建立三维占用地图。融合地图记录的占用格更多，学生可以观察桌椅和低矮障碍的空间结构；占用格数量并不能直接作为感知精度的评价。代价是增加相机点云生成、OctoMap 更新和数据传输费用，本次显示在线期间融合模式无线发送速率约为纯雷达模式的 2.13 倍。前置相机存在侧后视场缺口、近距缺测和对部分透明反光材料的测量限制，因此融合导航依然依赖雷达、里程计、IMU 与正确的传感器标定。

需要观察机器人车头视角时，可以在融合导航启动命令及电脑端 `run_live.sh` 中分别加入 `--rgb-preview`。RGB 在板端先节流至 5 FPS 再进行 JPEG 压缩，电脑 RViz2 同时显示实时画面与地图。静止检查中电脑端约收到 4.05 FPS。前述导航资源对照没有开启 RGB，学生可以独立测量开启它带来的数据量和 CPU 变化。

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
cd /mnt/d/Github/Ascend310/samples/case6
bash ros2/rviz/run_live.sh HwHiAiUser@192.168.1.116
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

## 对比练习 {#src-experiment-case6-h34}

对比课堂直道图和一张有弯道或阴影的道路图。为每张图记录左右车道线是否找到、叠加线与实际标线是否重合，以及报告显示的分类后端。挑一个失败例说明最可能的原因，再只调整一个车道线参数，用同样两张图复查。
