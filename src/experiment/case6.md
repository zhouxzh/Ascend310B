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

需要课堂测试数据时，在同一目录运行 `python scripts/download_datasets.py`，再运行 `python scripts/download_datasets.py --check` 复核 `datasets/`。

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

- **低矮障碍物**：单层雷达扫描平面约高 0.15 m。鞋、拖鞋、袜子、线缆、门槛、玩具和宠物低于扫描平面且没有轮廓穿过该平面时，不会产生激光回波；地图不会标记它们，碰撞监控器也看不到。这是本方案最重要的安全边界。
- **透明、反光和细薄物体**：玻璃门、镜子、黑色低反射表面、细椅脚和网状物可能漏检或产生多径回波。
- **高度与语义缺失**：地图只有占用/空闲/未知三态二维栅格；没有桌面高度、悬空物、台阶、坑洞等三维信息，也不能识别人或动物。
- **动态障碍**：不能预测行人或宠物轨迹；当前只保留方向性足迹预测，操作者必须能立即切断驱动。
- **覆盖不等于完成**：未知格（灰色）不能当成空闲；39.12% 的已知格只是人工暂停时的部分地图，探索器没有报告 `exploration_complete`。
- **定位依赖里程计和 IMU**：轮子打滑、碰撞、陀螺异常和 SLAM 求解延迟都会影响地图；本次调试中的多次目标失败就来自 TF 延迟。
- **深度相机需要配套工作**：启动深度相机不会自动获得低矮障碍保护；还要标定内参和与雷达的外参、做时间同步与盲区融合。相机本身也受视野、光照和透明/黑色表面影响。

在无人看管、有人或宠物走动、地面有低矮杂物、楼梯或跌落风险的场景中，不能只靠这套纯激光雷达方案保证安全。

## 对比练习 {#src-experiment-case6-h34}

对比课堂直道图和一张有弯道或阴影的道路图。为每张图记录左右车道线是否找到、叠加线与实际标线是否重合，以及报告显示的分类后端。挑一个失败例说明最可能的原因，再只调整一个车道线参数，用同样两张图复查。
