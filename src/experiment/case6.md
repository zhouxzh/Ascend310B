# 案例 6：智能小车

## 智能小车的应用背景与技术发展 {#src-experiment-case6-h1}

在室内巡检、物资配送和服务机器人等场景中，移动机器人需要在没有卫星定位信号的空间里完成自主行动。面对陌生房间，它首先要回答“我在哪里、周围有什么、哪些地方能够通行”，然后才能选择目标、规划路线并控制车轮。桌椅摆放变化、人员走动、传感器遮挡和车轮打滑都会使这个过程变得复杂。

完成这一任务需要把感知、定位、建图、规划和控制连接起来，而不能只让某一个模型识别出图像中的物体。本案例以一台真实室内小车为载体，让学生观察传感器数据如何变成地图，地图和机器人位姿如何支持自主探索，以及边缘计算设备如何在有限资源下增加语义感知。这样的练习既能帮助理解机器人系统，也能帮助分析定位误差、计算负载和运行安全等工程问题。

近年来，与本案例相关的研究主要集中在以下方向：

- **多传感器融合与稳健定位**：结合激光雷达、相机、轮式里程计和惯性测量，利用不同传感器的互补信息减轻遮挡、光照变化或车轮打滑的影响；融合后的效果仍取决于标定、时间同步和环境条件。
- **语义地图与场景理解**：在几何地图中关联物体类别或实例，让机器人不仅知道障碍物在哪里，还能表达观察到的物体是什么。开放环境中的新类别、遮挡和跨帧关联仍是研究难点。参见[开放世界语义 SLAM 综述](https://doi.org/10.3390/s25164994)。
- **动态环境中的地图维护与导航**：人员和物体的位置会变化，机器人需要区分短时观测与可长期使用的地图信息，并在运动中处理动态障碍。参见[动态环境中移动机器人导航综述](https://doi.org/10.3390/s25113394)。
- **资源受限设备上的实时协同**：在边缘设备上协调传感器采集、定位、导航和模型推理，权衡地图细节、更新频率、计算开销与系统稳定性。不同任务可以按需分配到车载设备或外部计算机。

这些方向仍在持续发展。本案例选择其中适合教学和实车观察的部分：使用实际传感器和 ROS 2 完成建图与导航，按需运行语义模型，并通过实验理解精度、实时性和资源占用之间的关系；它不以解决开放世界识别或长期自主运行等研究问题为目标。

### 实车硬件与案例任务

本案例使用轮趣科技 R550 差速底盘，车载香橙派昇腾 310B 8T 开发板负责运行机器人程序。底盘提供运动执行与轮式里程计，M10P 激光雷达提供周围障碍的二维扫描，Astra S RGB-D 相机提供彩色图像与深度观测，惯性测量单元（IMU）补充运动信息。图1展示实车的正面和侧前方，读者可以对照辨认传感器、底盘和开发板。

![R550 智能小车实车正面与侧前方](img6/r550-chassis-views.png){#fig:case6-r550-chassis .case6-textbook-figure width=130mm}

*图1　R550 智能小车实车外观。左侧展示激光雷达和深度相机，右侧展示车轮、底盘及车载开发板。*

实验使用 ROS 2 Humble 连接各功能节点，利用 SLAM Toolbox 或 RTAB-Map 建立地图与估计位姿，通过 Nav2 和探索程序规划运动，并在电脑端 RViz2 中观察地图、位姿与传感器数据。昇腾 NPU 按需运行语义分割、点云分割或人员检测模型，为地图补充类别、实例或人员候选；可选的 Open3D 重建在电脑端融合 RGB-D 数据。独立 1 cm 建图与后续融合导航稳定性测试属于不同实验，结果和限制将在相应章节分别说明。

完成本案例后，学生应能够：

- 理解 ROS 2 节点、话题、服务、动作及 TF 坐标系在导航系统中的用途。
- 观察二维栅格地图与三维点云，比较不同传感器及 SLAM 框架的建图效果。
- 在监督条件下完成自主探索与返航，利用 RViz2 和 ROS 2 命令分析运行状态。
- 按需启用昇腾 NPU 感知模型，为几何地图补充物体类别、实例和人员位置，并观察静止条件下的人员运动轨迹。

### ROS 2、SLAM、Nav2 和 RViz2 的关系 {#case6-ros2-architecture}

ROS 2 是机器人软件的通信与运行框架，运行在 Ubuntu 22.04 上。节点通过话题、服务和动作交换消息，分布式通信采用 DDS（数据分发服务）。各功能共同组成从传感器到运动执行的闭环。

![ROS 2 智能小车整车架构、CPU 导航与 NPU 语义感知支路](img6/board-mapping-flow.png){#fig:case6-board-mapping-flow .case6-textbook-figure width=131.4mm}

*图2　智能小车的板端占据建图控制、NPU 感知与电脑 RViz2 显示架构。可选的电脑端 Open3D 网格链路在后文单独介绍。*

- **SLAM（同步定位与建图）**根据传感器观测和运动估计更新地图，同时计算机器人在地图中的位置。
- **Nav2（导航框架）**读取地图、TF 和实时障碍观测，使用规划器、控制器及碰撞监控完成目标导航。
- **explore_lite（自主探索）**从地图的已知与未知区域边界选择目标，通过 Nav2 的 `NavigateToPose` 动作提交目标。案例程序还管理任务结束和返航。
- **RViz2（机器人三维可视化工具）**订阅地图、TF、机器人模型和传感器数据。当前电脑端查看器通过 SSH 单向转发显示指定话题，运动控制在开发板独立执行。
- **昇腾 NPU**在启用语义模型时执行 OM 神经网络推理，CPU 负责数据准备、后处理和 ROS 2 消息发布。Nav2 使用实测激光和深度障碍数据；融合模式可选将新鲜人员观测作为附加限速输入，不能将语义候选当作已验证的障碍物真值。

### 从程序入口认识节点 {#case6-ros2-entry}

`native_room.py` 是本案例的实际启动入口。它根据传感器和定位选项启动驱动、EKF、地图节点及 Nav2 各服务器，检查节点通信和速度链，随后启动探索器。启用语义模型时，在建图节点就绪后启动 PyACL 工作进程和 ROS 2 桥接节点，再进入导航任务。

- `ros2/src/ascend_r550_driver/`：R550 串口驱动、里程计与底盘运动。
- `ros2/src/ascend_r550_navigation/native_room.py`：选择传感器、启动定位与建图、管理 Nav2 自主探索和返航。
- `ros2/src/ascend_r550_navigation/config/`：ROS 2 通信、SLAM、定位与导航参数。
- `vision/semantic_static_worker.py`：读取感知输入，通过 PyACL 执行指定 OM 模型。
- `ros2/src/ascend_r550_navigation/semantic_static_bridge.py`：订阅图像或雷达消息，将推理结果转换到地图坐标并发布。
- `ros2/rviz/run_live.sh` 与 `map_relay.py`：启动电脑端 Docker RViz2，并单向转发板端显示所需话题。
- `ros2/rviz/mesh_fusion.py`：可选的电脑端 Open3D RGB-D 表面融合节点，将实测几何与模型语义关联后发布给 RViz2。

在导航程序中，`--sensor lidar`、`--sensor fusion` 和 `--sensor depth` 分别选择纯激光雷达、雷达与深度融合，以及纯 RGB-D。`--localization wheel-imu` 在雷达和融合模式下使用 EKF 与 SLAM Toolbox；`--localization rtabmap` 使用 EKF 运动先验及 RTAB-Map。纯深度加 `wheel-imu` 使用 EKF 与 OctoMap 作为轻量基线。默认底盘禁驱，使用 `--supervised` 才启动受监督的运动任务。

### ROS 2 话题与坐标变换 {#case6-ros2-topics}

轮式里程计、IMU、激光扫描、图像和地图通过 ROS 2 话题传输。本案例的 EKF 订阅 `/odom` 与经过处理的 `/nav_imu`，发布 `/odom_combined` 和 `odom_combined → base_footprint` 变换。SLAM Toolbox 或 RTAB-Map 提供 `map → odom_combined`，静态变换和相机驱动关联车身与传感器坐标系。

以一次雷达扫描为例，点在 `laser` 坐标系中的位置通过 TF 依次变换到 `base_footprint`、`odom_combined` 和 `map`。其中 `odom_combined` 保持连续的局部运动估计，`map` 允许 SLAM 对累计误差进行修正。RViz2 将 Fixed Frame 设为 `map`，即可把不同来源的观测显示在统一空间。TF 缺失或时间戳失配时，消息即使正常发布也可能无法正确绘制。

话题适合持续传输消息，例如 `/scan` 和 `/map`。服务适合一次请求和响应，例如底盘的 `/ascend_r550_driver/enable`。动作适合持续执行的任务，Nav2 的 `/navigate_to_pose` 可以提供目标执行反馈及最终状态。案例程序负责调用相关接口，学生主要通过查询命令观察运行状态。

在后面的静止实验中，学生将使用 `ros2 node list`、`ros2 topic list -t`、`ros2 topic info /scan` 和 `ros2 action info /navigate_to_pose` 核对节点及接口，再使用 RViz2 观察地图和机器人模型是否正确重合。

## 激光雷达定位与二维建图 {#case6-r550}

R550 的轮式里程计给出位移估计，惯性测量单元（IMU）提供角速度，扩展卡尔曼滤波（EKF）融合两者作为运动先验。激光雷达通过匹配周围障碍的扫描建立地图并修正位姿。ROS 2 的 TF 坐标变换把地图、车身和传感器坐标关联起来。底盘接口、标定和速度安全配置见[底盘工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/06-r550-chassis-driver.md)。

### 纯激光雷达地图的含义 {#case6-lidar-mapping}

二维激光雷达在固定高度扫描，通过同步定位与建图（SLAM）将扫描和位姿更新到占用栅格。下图来自 8T 开发板实际完成的五目标探索。

![本次保存的纯激光雷达房间地图](img6/pure-lidar-map.png){#fig:case6-pure-lidar-map .case6-compact-figure}

*图3　纯激光雷达房间占用栅格地图。白色为空闲，黑色为占用，灰色为未知区域；已知格占 39.12%。*

该地图分辨率约 4 cm，已知格占 39.12%。五个目标成功说明实验达到设定任务数量，判断全房间覆盖还需要观察未知区域。

### 定位、路径规划与控制 {#case6-lidar-map-stack}

SLAM Toolbox 在线更新二维地图 `/map`，EKF 提供连续运动估计。Nav2 全局代价地图结合占用栅格、实时障碍及膨胀区域确定通行代价，局部代价地图随机器人移动更新附近障碍。探索器 `explore_lite` 从已知空闲区与未知区的边界选择目标，向 `bt_navigator` 提交 `/navigate_to_pose` 动作。行为树组织 `planner_server` 计算路径、`controller_server` 跟随路径以及必要的恢复动作。

控制器把速度发布到 `/room/nav_vel`，`velocity_smoother` 平滑速度后发布到 `/room/smoothed`，`collision_monitor` 检查扫描和深度障碍并输出 `/room/safe_cmd_vel`，最后由 `ascend_r550_driver` 驱动底盘。底盘反馈再次进入 EKF，形成连续控制闭环。融合模式使用 `/room/depth_navigation` 补充深度障碍观测；启用深度记忆后还会使用 `/room/fused_map`。

SmacPlannerHybrid 在位置和车头方向共同构成的状态空间中搜索满足最小转弯半径的路径。使用 REEDS_SHEPP 运动模型时可在狭窄空间前进和倒车。控制链通过碰撞预测、速度平滑和底盘独立保护检查运动指令。遇到 TF 过期、无可达目标或传感器故障时，应暂停、重新规划或停止任务。具体规划参数和故障处理证据见[纯雷达建图实测](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/08-r550-pure-lidar-mapping.md)和[导航工程记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/07-r550-native-navigation.md)。

### 二维雷达的感知盲区 {#case6-lidar-map-limits}

当前车载雷达扫描面离地约 0.22 m，低于扫描平面的鞋、线缆、门槛或宠物可能没有雷达回波。透明反光目标也可能漏检。单层二维地图无法表达悬空物、台阶、物体高度和人员语义。轮胎打滑和 IMU 误差还会影响位姿估计。

加入深度相机能够补充前向三维空间信息，但相机也有视场和测距限制。实车运动必须由现场人员监护，且能立即切断驱动。

## RGB-D 感知与 ROS 2 图像通信 {#case6-rgbd-dds}

使用 Orbbec Astra S 短距离结构光相机补充二维激光雷达的高度信息。相机在 ROS 2 Humble 中发布 16 位毫米深度图；按需启用 RGB 图像，点云由深度图及相机内参计算。导航入口支持 640×480 和 320×240 两种深度采集配置，RGB-D 模型或 RTAB-Map 启用彩色及深度对齐。先在 RViz2 中观察传感器数据，再理解深度感知如何参与导航。

### 深度相机的原理与选型 {#case6-rgbd-camera-selection}

普通 RGB 摄像头记录每个像素的颜色，深度相机还测量视野中物体表面的距离。RGB-D 相机同时提供彩色图和深度图，配合相机内参即可把图像中的像素还原到三维空间。对于智能小车，深度相机可用于补充二维雷达的高度信息，并为物体定位、空间检测和三维地图提供数据。

常见深度测量方案有三类：

**表1　深度感知技术及适用条件**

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

**表2　深度相机 ROS 2 原始话题**

| 话题 | 消息类型与含义 |
| --- | --- |
| `/camera/color/image_raw` | `sensor_msgs/Image`，RGB 彩色图 |
| `/camera/depth/image_raw` | `sensor_msgs/Image`，本设备为 16UC1 毫米深度 |
| `/camera/color/camera_info` | `sensor_msgs/CameraInfo`，彩色相机内参，用于对齐 RGB-D 模型 |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo`，深度相机内参 |
| `/camera/depth/points` | `sensor_msgs/PointCloud2`，XYZ 完整点云，按需启用 |

在开发板上使用 `ros2 topic list`、`ros2 topic info` 和 `ros2 topic hz` 检查话题。测量深度时还要使用已知距离的靶标核对实际单位、有效范围和误差。完整的换板安装命令与故障处理见 [Astra S 工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

### 从板端采集到桌面订阅 {#case6-rgbd-transport}

相机驱动调试曾比较过两种远程显示方式。SSH 转发需要额外序列化及重新发布消息，独立的 `astra_preview` 实验采用 ROS 2 DDS 单播，让 Docker 中的 RViz2 直接订阅开发板上的话题。图4和表3记录这一相机预览实验。

![Astra S 深度相机到 RViz2 的 DDS 数据链路](img6/rgbd-dds-flow.png){#fig:case6-rgbd-dds-flow .case6-compact-figure width=74.0mm}

*图4　独立相机预览实验中，Astra S 数据经 DDS 单播传输至 RViz2。*

RGB 与深度预览使用 JPEG 和 compressedDepth 传输，图像分辨率均保持 640×480。预览点云由降采样后的深度图及同步的相机内参生成。初次采用横纵各 4 倍降采样，网络继续优化后采用横纵各 8 倍降采样，预览点云为 80×60。原始深度图保持完整，可在昇腾 310B 板端进行计算；需要完整 XYZ 点云时可启用对应组件。

ROS 域采用 78，两端配置 Cyclone DDS 静态对等地址和单播端口，并为 Docker 映射 UDP 端口 26910～26929。配置和启动脚本位于 [astra_preview](https://github.com/zhouxzh/Ascend310B/tree/main/samples/case6/ros2/astra_preview)。在板端将 `board.xml` 复制为 `board.local.xml`，在电脑端将 `docker.xml` 复制为 `docker.local.xml`，再将副本里的示例 IP 修改为实际板卡和电脑地址。启动脚本优先读取本地副本，副本不会被 Git 跟踪。

### 两种显示方式的实测对比 {#case6-rgbd-benchmark}

同一块 Ascend310B4 / 8T 板通过 Wi-Fi 连接电脑，桌面订阅端接收频率如下。两组 DDS 配置均使用单客户端 18 秒采样。

**表3　不同传输方式的实测接收频率**

| 数据 | SSH 转发（Hz） | 初次 DDS（Hz） | DDS 继续优化（Hz） |
| --- | ---: | ---: | ---: |
| RGB 图像 | 1.63 | 9.49 | 15.03 |
| 深度图像 | 1.87 | 16.75 | 13.70 |
| 点云 | 1.29 | 3.92 | 16.20 |

压缩 RGB 与深度预览并将预览点云降至 80×60 后，桌面点云接收频率由 SSH 的 1.29 Hz 提升到 DDS 优化后的 16.20 Hz。但 RViz2 渲染约 31 FPS，即使没有新消息，也可以重复绘制最近的数据。学生应区分传感器采集频率、网络接收频率和渲染频率。

该相机预览实验中板端至电脑的 TCP 接收吞吐为 44.84 Mbit/s，可作为当时网络条件的参考。实际方案可在板端运行模型，并按需求将压缩 RGB-D 发往电脑重建；联合导航负载下的吞吐和稳定性需要单独测量。JPEG 编码、DDS 载荷、网络及全部测量参数见[相机传输实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

## 从深度图到三维占用地图 {#case6-rgbd-mapping-dataflow}

上一节测试了相机图像怎样传到电脑。本节将所有三维建图计算放在昇腾 310B，电脑仅使用 RViz2 显示板端输出。学生需要观察从深度图到点云、体素和导航的整个数据处理过程，理解为什么采集分辨率、点云密度、地图分辨率及传输频率是不同参数。

### 计算原始深度数据量 {#case6-depth-frame-size}

Astra S 在相机内部计算深度，通过 USB 向开发板输出 `16UC1` 图像，即每个像素使用 16 位无符号整数表示深度。本案例的深度单位为毫米，例如数值 800 表示约 0.8 m，无效像素按驱动定义处理。

只考虑原始像素，宽度 $W$、高度 $H$、每秒 $f$ 帧的深度图，单帧大小为 $B=W\times H\times 2$，数据速率为 $Bf$。

**表4　深度图分辨率与理论数据量**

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

**表5　点云降采样与单帧数据量**

| 点云分辨率 | 降采样方式 | 每帧采样位置 | 理论每帧点云载荷 |
| --- | --- | ---: | ---: |
| 320×240 | 原始像素投影 | 76800 | 1228800 B |
| 160×120 | 横纵各 2 倍 | 19200 | 307200 B |
| 80×60 | 横纵各 4 倍 | 4800 | 76800 B |

实际有效点数还取决于深度有效范围及反射情况。融合导航选择 80×60 点云，以减少板端投影、碰撞检查和地图更新的工作量。普通融合配置使用 5 Hz 点云限频；融合导航同时启用板端语义或桌面网格时，相机按步长直接发布导航点云，30 Hz 深度采集时步长为 5，实际频率须测量。纯雷达导航加独立桌面网格是另一条配置，深度不参与 Nav2 避障。按 5 Hz 和表5的消息布局计算，80×60 点云理论载荷为 3.072 Mbit/s；若同频发送完整 320×240 点云则为 49.152 Mbit/s。这些是理论值，并非所有模式的实测网络速率。

OctoMap 进一步将点云融合为三维占用空间。本节从已经验证的 5 cm 三维体素分辨率出发，再进行 2.5 cm 对照，每轮都只运行一套板端三维地图。5 cm 指最小体素边长，因此墙、桌椅边缘和细小结构在显示时会呈现方块状。点云降采样也可能减少细小物体的可见点。这两项是本案例三维地图细节的明确影响因素，相机测距精度、标定及 TF 误差仍需要用实物分别验证。

二维 SLAM 另有 4 cm 的平面占用栅格，供全局导航使用。每轮实验只使用一种 OctoMap 体素分辨率，以便比较三维地图细节和资源开销。

### 昇腾 310B 的板端几何建图 {#case6-board-only-mapping}

结合图2，在下面的板端深度记忆配置中，`native_room.py` 将相机、SLAM、OctoMap 和 Nav2 启动在开发板上。桌面网格配置的处理位置不同，不能将此描述套用于所有启动参数。

- **接收深度图和相机内参**在 310B 端完成，320×240@30 Hz（采集配置）。
- **计算导航点云**在 310B CPU 上完成，80×60。普通融合支路将 `/camera/preview/depth/points` 限频到 5 Hz 后发布 `/room/depth_navigation`；低频 RGB-D 支路由相机直接发布该话题。下表的历史测量使用先前 8 Hz 限频配置。
- **定位及二维建图**在 310B 端完成，SLAM Toolbox，4 cm 栅格。
- **三维体素建图**在 310B CPU 上完成，`--octomap-resolution` 选择 5 cm 或 2.5 cm 的单套 OctoMap。融合深度记忆模式的 `/room/octomap_points` 配置为 0.5 Hz。
- **路径规划、避障与控制**在 310B 端完成，Nav2、explore_lite 与底盘驱动。
- **可视化**在电脑端完成，接收并显示板端已经生成的地图、点云、扫描及 TF。

启用 `--depth-memory` 时，三维占用图的二维投影与 SLAM 原始地图合并为 `/room/fused_map`，供全局规划器和探索器使用；未启用时不能假定存在该融合地图。原始激光和深度点云继续参与实时障碍更新，局部移动窗口中的体素层用于保留近处三维障碍观测。实际导航时电脑通过 `map_relay.py` 单向接收板端话题，优先显示可用的融合地图，并使用低频 OctoMap 输入点云作为远程点云预览。板端 ROS 域为 90，电脑 Docker ROS 域为 91，容器通过本地 ROS 2 消息显示地图与机器人模型。板端占据建图、控制和避障均在 CPU 上运行，NPU 神经网络属于可选语义扩展。

### 单分辨率的体素精度对照实验 {#case6-single-resolution-voxel-comparison}

保持相同的 320×240 深度图、80×60 点云和 RViz2 转发配置，在同一台昇腾 310B 8T、同一静止环境分别运行 5 cm 和 2.5 cm 的单套 OctoMap。每轮禁电建图，节点启动后采样 60 秒，板端完成地图计算，电脑仅显示。两轮都成功保存地图，底盘没有非零速度写出。

**表6　OctoMap 体素分辨率实测对比**

| 实测指标 | 5 cm 体素 | 2.5 cm 体素 |
| --- | ---: | ---: |
| 导航点云频率 | 6.99 Hz | 6.95 Hz |
| OctoMap 平均 CPU | 3.56% | 10.48% |
| 占用体素显示快照 | 236 | 761 |
| 保存的三维地图大小 | 2492 B | 10888 B |
| 板端无线平均发送速率 | 1.183 Mbit/s | 1.221 Mbit/s |

CPU 的 100% 对应一个逻辑核。体素边长减半使 OctoMap CPU 增加约 6.92 个百分点，而实际点云频率几乎不变。最终三维地图文件约为原来的 4.37 倍，无线平均发送速率只增加约 3.2%。八叉树可将占用情况一致的子体素剪枝成较大的父体素，所以 2.5 cm 地图的 761 个显示体素包含 760 个 2.5 cm 体素与一个 5 cm 父体素。这仍是一棵八叉树。在本轮静止场景下，2.5 cm 体素可以显示更细的占用结构，增加的板端计算负担仍然较小，故选取 2.5 cm 作为本节精细建图实验的单一分辨率。

2.5 cm 描述体素空间大小，实际测距精度还受原始深度误差、采样和定位影响。两轮是在相同静止场景独立采集的点云，没有用已知尺寸目标测量真实几何误差。静止比较用于选择体素分辨率，连续运动和返航通过下面的独立实车实验验收。

### 观察三维地图与运动轨迹 {#case6-single-resolution-results}

采用 2.5 cm 的单套板端 OctoMap 完成了五目标探索、返航及地图保存。运动过程中 OctoMap 的平均 CPU 占用由静止实验的 10.48% 增至 21.94%，说明地图规模和持续更新会增加实际开销。

![Docker RViz2 显示最终融合二维地图、2.5 cm 三维占用体素、R550 模型及连续运动轨迹](img6/r550-fused-25mm-trace-rviz.png){#fig:case6-fused-25mm-rviz .case6-textbook-figure}

*图5　RViz2 显示的二维融合地图、2.5 cm 三维占用体素与实车轨迹。*

蓝色体素表示深度相机观测到的三维障碍，平面栅格用于导航，橙线和粉线分别为探索和返航轨迹。分辨率选择应兼顾所需细节与计算负载，完整试验条件和资源数据见[三维建图工程记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/14-r550-hybrid-3d-mapping-optimization.md)。

## 自主探索、返航与建图框架选择 {#case6-lidar-rgbd-comparison}

纯激光雷达与雷达、深度相机融合均能完成室内五目标探索。下面的实车轨迹采用同一种经过点返航方法。融合模式能记录更多低矮障碍和三维占用空间，但前置相机仍有侧后方盲区，且增加了点云、建图及传输负载。

![两种模式使用相同返航方法的二维地图与实际运动轨迹](img6/r550-navigation-trajectory-comparison.png){#fig:case6-navigation-map-comparison .case6-textbook-figure}

*图6　纯激光雷达与雷达、深度相机融合模式的探索及返航轨迹。蓝线为探索，紫线为返航，绿色星标为起点，红色菱形为最终位置。*

路径长短、恢复次数和地图覆盖都会影响任务耗时。不同轮次的实测结果可验证系统功能，比较算法性能还需同路线、同起点和多轮复测。历史完整结果见[纯雷达与融合导航对照](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/16-r550-lidar-rgbd-comparison.md)。

### 自主探索、返航与故障恢复 {#smart-car-mission-flow}

小车完成串口、IMU、传感器自检后建立初始地图，探索器选择可达前沿目标，Nav2 完成规划、控制和碰撞预测。达到设定目标数、没有可达前沿或长时间无进展后，停止探索并返航。程序优先直接规划到原点，受阻时根据本次轨迹选择历史经过点重新规划。

![智能小车自主探索与自动返航程序流程](img6/smart-car-navigation-flow.png){#fig:smart-car-navigation-flow .case6-compact-figure width=112.2mm}

*图7　智能小车自主探索、自动返航及地图保存流程。*

返航位置动作成功表示到达地图中的目标位置。车辆的真实终点偏差还应通过独立定位或停靠传感器验证。故障恢复流程与正常任务流程共用停车、重新规划和停驱保护。

![智能小车驱动保护、任务暂停及自主故障恢复](img6/smart-car-fault-recovery-flow.png){#fig:smart-car-fault-recovery-flow .case6-textbook-figure width=141.1mm}

*图8　智能小车驱动保护、任务暂停与故障恢复流程。*

正常控制的速度平滑上限为前进 0.07 m/s，底盘还独立检查速度、传感器时效和控制源。短时故障须在取消旧动作、确认静止并恢复传感器后重新使能，持续故障则保持停驱。完整保护门限和实车修复回归见[导航恢复记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/18-smart-car-recovery-regression.md)。

### 纯深度相机导航 {#smart-car-depth-navigation}

Astra S 的深度视场约 58.4°，远小于周向激光扫描，车身转向时未观测的侧后区域仍是未知。SLAM Toolbox 接收二维 `LaserScan`，可以将深度点云投影成前向虚拟扫描再接入。由于窄视场、连续扫描重叠不足以及相机无回波，历史实车试验中该配置的二维建图范围有限，定位和转向不稳定，三轮均未完成首个探索目标。

一种轻量基线使用轮式里程计与 IMU 的 EKF 位姿累积深度点云，生成 OctoMap 和二维投影。EKF 融合轮速和惯性测量，提供连续位姿，也可以为 SLAM Toolbox 或 RTAB-Map 提供运动先验。该轻量基线已完成短距离探索和返航，长期运动中的里程计漂移需要额外定位约束。

### RGB-D SLAM 与位姿图优化 {#smart-car-rgbd-slam}

RTAB-Map 利用 RGB 图像特征和对齐深度建立视觉空间约束，通过位姿图优化修正运动估计，并在匹配条件满足时加入回环约束。本案例以 EKF 为运动先验，使用 RTAB-Map 优化后的 `map → odom_combined` TF 和二维地图进行规划，并通过 OctoMap 深度投影补充未观测的三维空间。

![RGB-D 图优化定位、地图和导航数据流](img6/smart-car-rgbd-slam-flow.png){#fig:smart-car-rgbd-slam .case6-textbook-figure width=111.5mm}

*图9　RGB-D 图优化定位、融合地图与导航数据流。*

局部避障使用实时深度障碍观测，未知距离保持无效值。RTAB-Map 也支持激光 ICP 配准，在融合模式下还可利用 RGB 外观提出回环候选。使用静止状态下的独立激光扫描作为物理位置和航向参考时，纯 RGB-D 导航过程仍由相机、里程计和 IMU 完成。

### 三种传感器与两种 SLAM 框架的实测比较 {#smart-car-three-sensor-regression}

下表选取各模式已有的代表性实车结果。融合模式的 SLAM Toolbox 使用独立深度障碍层和 OctoMap，RTAB-Map 使用激光 ICP 与 RGB-D。纯深度 SLAM Toolbox 对应历史虚拟扫描配置，当前 `wheel-imu` 纯深度入口实际使用 EKF 与 OctoMap。

**表7　五目标自主探索和独立返航误差对比**

| 模式及框架 | 探索目标 | 直接返航 | 地图位置残差（m） | 独立位置（m） | 独立航向（°） |
| --- | ---: | --- | ---: | ---: | ---: |
| 纯雷达 SLAM Toolbox | 5/5 | 成功 | 0.134 | 未采集 | 未采集 |
| 纯雷达 RTAB-Map | 5/5 | 成功 | 0.091 | 0.101 | 1.69 |
| 融合 SLAM Toolbox | 5/5 | 成功 | 0.151 | 未采集 | 未采集 |
| 融合 RTAB-Map | 5/5 | 成功 | 0.156 | 0.142 | 14.89 |
| 纯深度 SLAM Toolbox（历史虚拟扫描） | 0/5 | 探索失败 | 未返航 | 未返航 | 未返航 |
| 深度相机 OctoMap + 轮速/IMU EKF | 5/5 | 成功 | 0.111 | 未采集 | 未采集 |
| 纯深度 RTAB-Map | 5/5 | 成功 | 0.203 | 0.209 | $-0.07$ |

地图位置残差来自程序内的定位坐标；独立位置与独立航向来自起终点参考扫描配准，历史轮次未采集这两项时仅保留地图残差。纯深度 SLAM Toolbox 三轮均未完成首个目标，改用轮速/IMU EKF 与深度 OctoMap 后，会话 `run-086-native` 完成五个目标、直接返航并正常退出。物理验收阈值为位置偏差不超过 0.25 m、航向误差绝对值不超过 0.15 rad（约 8.59°）。本次融合 RTAB-Map 位置动作成功，独立航向仍待改善；纯雷达与优化后的纯 RGB-D RTAB-Map 两项通过。各轮路线、起点及恢复配置存在差异。

在同一 8T 板上，两种框架分别在相同传感器模式下进行了静止禁电联调，采样时间为 45 秒。

**表8　SLAM 建图进程的静止资源占用**

| 模式与指标 | SLAM Toolbox | RTAB-Map |
| --- | ---: | ---: |
| 纯雷达建图平均 CPU（%） | 3.32 | 13.59 |
| 纯雷达建图平均 RSS（MiB） | 26.18 | 156.96 |
| 融合建图平均 CPU（%） | 4.26 | 34.43 |
| 融合建图平均 RSS（MiB） | 27.68 | 237.18 |

CPU 的 100% 对应一个逻辑核心。融合模式的预览配置存在差异，整机 CPU 须结合相机、规划与其他进程分析。在当前配置下，SLAM Toolbox 建图进程较轻量。

纯 RGB-D RTAB-Map 将地图和外部 OctoMap 的分辨率调至 5 cm，并优化深度缺测恢复后，完整任务的三核平均 CPU 从 98.47% 降至 82.97%，最终完成五目标探索及返航，位姿图记录了 40 条全局回环约束。轮次路径不同，该结果用于说明本案例的降载方案和回环能力。

因此，8T 实车默认采用 SLAM Toolbox 进行激光二维建图，按需增加独立深度避障与三维建图。没有物理雷达且需要视觉定位和回环的实验，采用 RTAB-Map。其他组合、降载优化、各轮完整资源统计、定位误差及失败证据见[三种传感器导航记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/19-smart-car-three-sensor-navigation.md)与[RGB-D SLAM 定位及导航实测](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/21-smart-car-rgbd-slam.md)。

## 使用 ROS 2 与 RViz2 完成导航实验 {#smart-car-docker-setup}

### 板端与电脑环境准备 {#case6-nav-preparation}

实车实验需要已配置的 Ubuntu 22.04、ROS 2 Humble、Nav2、雷达与可选的 Astra S 相机。教师按[底盘及导航配置](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/07-r550-native-navigation.md)完成硬件、系统依赖和雷达工作空间准备。首次在开发板案例目录安装 Python 依赖并构建底盘驱动、探索器：

```bash
cd ~/Ascend310B/samples/case6
bash setup.sh
bash ros2/src/ascend_r550_navigation/build_explore_lite.sh
bash ros2/src/ascend_r550_navigation/build_room_driver.sh
bash ros2/src/ascend_r550_navigation/build_room_explorer.sh
```

相机工作空间按照[相机驱动接入记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)准备。ROS 2 节点使用系统 ROS 环境，语义推理使用统一的 `ascend` Python 3.9.25 和 CANN 环境。学生先运行禁驱实验，确认地图、TF 和速度链，再进行教师现场监护的运动任务。

电脑可以使用 Docker RViz2 接收板端地图。首次在 WSL Ubuntu 的案例目录创建镜像：

```bash
docker pull --platform linux/amd64 \
  osrf/ros:humble-desktop@sha256:fb07245b32187d74350be25323d8ad2f8ca5c25c325759911a1eff2267a49c1e
docker build --platform linux/amd64 -t smart-car:humble ros2/astra_preview
```

以后直接复用该镜像，完整构建和故障排查见[Docker 显示环境](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/17-smart-car-docker-image.md)。

### 第一次运行：纯雷达与 RViz2 {#case6-first-navigation}

确认小车停驱，先在 8T 板端运行纯雷达模式。在终端执行：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --check-seconds 90
```

在电脑的案例目录另开终端启动显示程序，示例账号和 IP 替换为实际板卡的登录信息（SSH 密钥须已配置）：

```bash
bash ros2/rviz/run_live.sh board-user@192.0.2.10
```

RViz2 打开后，查看 `Live map`、`Laser`、`Local obstacle costmap` 和 `R550`，检查地图轮廓、扫描位置和机器人姿态。程序进入探索阶段后保持至少 90 秒禁驱观测，并检查 Nav2 是否产生有效速度请求。若场景没有可规划的探索目标，检查可能因无法获得速度请求退出，应查看会话日志和地图边界。

在开发板另一终端连接与原生导航相同的 ROS 域，核对运行图：

```bash
cd ~/Ascend310B/samples/case6
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI="file://$PWD/ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml"
ros2 node list
ros2 topic list -t
ros2 topic info /scan --verbose
ros2 action info /navigate_to_pose
timeout 8 ros2 run tf2_ros tf2_echo map base_footprint
ros2 topic info /room/safe_cmd_vel --verbose
```

预期可以观察到 `ekf_filter_node`、`slam_toolbox`、`planner_server`、`controller_server`、`bt_navigator` 与 `collision_monitor` 等节点。TF 命令应给出 `map` 到 `base_footprint` 的变换；安全速度话题的发布者应为碰撞监控器、订阅者包含底盘驱动。此时不发送运动或使能请求。若 RViz2 无地图，应先检查板端 `/map` 是否已发布，再检查 SSH 转发和 TF。程序结束后核对其退出状态及会话记录，再开始下一轮。

### 融合建图实验：测量深度数据链路 {#case6-hybrid-mapping-experiment}

保持上述板端 `ascend` 与 CANN 环境，确认前一会话已结束。使用 5 cm OctoMap 启动 90 秒禁驱融合建图。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-width 320 \
  --depth-memory --octomap-resolution 0.05 --check-seconds 90
```

电脑端复用前面的 RViz2 启动命令，增加 `Astra S 3D point cloud` 与 `OctoMap 3D occupancy` 显示，观察平面地图和三维点云。同时在另一板端终端测量话题：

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

两轮分别采用 `--octomap-resolution 0.05` 和 `--octomap-resolution 0.025`，每轮结束后再启动下一轮。保持场景和其他参数不变。记录点云速率、地图细节及计算负荷。此处未启用语义模型和桌面网格，当前普通融合支路采用 5 Hz 限频；旧版 8 Hz 历史实测只作参考。

### 实车实验：运行选定的导航方案

完成静止检查后，由现场教师确认障碍场景与停驱措施。若需要使用 RTAB-Map，在已安装 ROS 2 Humble 的 ARM64 板端先运行：

```bash
cd ~/Ascend310B/samples/case6
bash ros2/src/ascend_r550_navigation/prepare_rtabmap.sh
```

保持前面使用的 `ascend` 与 CANN 环境，回到案例目录，每次选择以下一组命令。本实验显式设定 5 m 探索半径和最多五个成功目标，实际活动范围还受地图、障碍和驱动保护限制。所有运动命令仅在教师现场监护时执行。

```bash
# 纯雷达：SLAM Toolbox
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --supervised \
  --explore-radius 5 --max-explore-goals 5

# 雷达与深度融合：SLAM Toolbox + OctoMap
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --supervised \
  --explore-radius 5 --max-explore-goals 5 --depth-width 320 --octomap-resolution 0.05

# 纯 RGB-D：RTAB-Map
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor depth --localization rtabmap --supervised \
  --explore-radius 5 --max-explore-goals 5 --depth-width 320 --octomap-resolution 0.05
```

记录探索目标数、返航状态、真实的起终点偏差和地图文件，完成一轮后确认底盘停驱，再启动下一模式。需要正常停止时，在另一已激活环境的终端运行：

```bash
python -B ros2/src/ascend_r550_navigation/native_room.py --stop
```

该命令请求程序协作退出。异常运动时须立即由现场人员切断驱动电源。完整运行参数、碰撞恢复补丁及实车记录见[导航工程文档](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/21-smart-car-rgbd-slam.md)。

### 可选扩展：实时预览与语音提示 {#smart-car-voice-prompts}

融合导航启动命令和电脑端查看器可以加入 `--rgb-preview`，用于观察实时彩色画面。加入 `--voice` 可在本地播放前进、转向、倒车、返航和任务结束提示，音频为异步播放，控制链独立运行。运行时可使用 ROS 2 服务 `/room/voice_enabled` 开关播报，完整命令及验证记录见[车载语音记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/21-smart-car-rgbd-slam.md#中文动作语音提示)。


## 昇腾 NPU 感知与地图语义显示 {#case6-npu-semantic-perception}

前面的几何地图回答空间是否被障碍物占据、机器人能否通过。当我们在地图上观察桌子、椅子和移动的人时，还需要类别、实物实例和连续位置。R550 的 M10P 提供二维扫描序列，Astra S 提供配准的彩色图像、深度图和相机内参。两者通过 ROS 2 时间戳和坐标变换关联到地图，昇腾 310B 的 NPU 为几何数据补充语义信息。

这一扩展的学习目标是根据输入合同、同数据集精度、实际延迟和整机资源决定启用哪些模型，并能利用 msProf 解释不同算力开发板的性能差异。

### CPU 与 NPU 怎样协同工作 {#case6-npu-pipeline}

在本案例中，昇腾 NPU 的作用是加速已转换为 OM 的神经网络。ROS 2 传感器通信、SLAM 的扫描或图优化、OctoMap、Nav2 的规划与控制均由 CPU 执行。几何导航可以独立运行，语义感知通过 `--semantic-model` 按需启用。

一次 RGB-D 语义推理由以下程序共同完成：

1. `semantic_static_bridge.py` 订阅彩色图像、对齐深度及 `CameraInfo`，按时间戳匹配输入，并检查采集时刻能否查询到 `map` 变换。
2. `semantic_static_worker.py` 通过 Unix socket 接收数据，CPU 完成模型专用预处理。例如 EMSANet 将 RGB 和深度缩放至 640×480 并归一化。
3. `AclModel` 通过 CANN PyACL 加载经过 SHA-256 校验的 8T OM，管理设备上下文、输入输出缓冲并执行 NPU 推理。
4. CPU 对模型输出进行类别、实例或人员候选解码。RGB-D 语义像素结合原始深度与相机内参恢复三维坐标，桥接节点使用采集时刻的 TF 转换到 `map`。
5. 桥接节点发布 `/perception/semantic_points`、`/perception/semantic_markers` 或 `/perception/person_markers`，以及模型预览等消息。`map_relay.py` 将可视化话题转发到电脑，由 RViz2 叠加在实时几何地图上。

NPU 模型的推理延迟、CPU 前后处理时间和传感器至显示的总延迟属于不同指标。当前导航入口每次只启动一种模型，RGB-D 模型默认 0.5 Hz，雷达模型默认 1 Hz，可通过 `--semantic-hz` 调整至不超过 5 Hz。桥接节点限制每种输入最多一个在途推理请求，超出处理能力时降低有效更新频率。模型输出用于可视化和对照实验；融合模式可选用新鲜人员候选作为速度限制，碰撞监控和 Nav2 的障碍代价地图仍使用实测激光与深度几何。

### 多传感器模型怎样产生语义信息 {#case6-npu-model-principles}

**RGB-D 语义分割**

ESANet 采用 RGB-D 双编码器和多尺度特征融合，输出每个像素的物体类别，可结合深度投影到三维地图。SUNRGB-D 的 37 类模型使用 640×480 固定输入。EMSANet 采用 RGB-D 编码器和多任务解码器，在语义分割之外还输出实例中心、偏移、朝向及场景信息，使地图能够区分同类的不同实物。两者的全分辨率输入相同。

**RGB-D 深度补全**

DFNet 接收 320×240 的 RGB 图像与深度图，利用深度补全网络恢复缺失深度，可用于观察近距离透明物体并生成辅助点云。

FDCT 同样接收 320×240 的 RGB-D 图像，采用单次聚合卷积模块（OSA）、跨层捷径和融合分支保留细节，并通过像素重排恢复深度图分辨率。它与 DFNet 组成深度补全对照。本案例的 FDCT 采用米制深度输入和输出，原始缺失测量置零，输出的预测深度单独用于辅助显示。[FDCT 论文](https://arxiv.org/abs/2307.12274)。

**二维激光雷达人员检测**

DROW3 使用二维激光扫描的局部距离窗口进行一维分类与回归，预测单帧人员候选的目标中心和置信度。DR-SPAAM 在局部窗口的基础上引入上一帧的记忆特征，输出连续人员候选以及供下一帧使用的时序状态，为外部跟踪器提供位置观测。

**三维点云语义分割**

PointNet 接收 4096 个点的 XYZ、RGB 及归一化位置特征，使用共享逐点网络与对称最大池化，输出 13 类室内点级语义。PointNet++ 进一步使用分层局部邻域采样、集合抽象和特征传播，将点云及 CPU 生成的几何张量作为输入，利用局部空间关系提高语义分割精度。

EMSANet 将同步 RGB-D 图像中的像素标记为类别或物体实例，再使用前面学习的深度反投影公式把像素转成三维点，并利用 TF 变换到地图坐标。实例可以显示类别、位置和空间范围。DR-SPAAM 使用时序特征提供人员检测候选。在独立静止感知实验中，雷达位置固定，CPU 跟踪器可关联短期轨迹 ID、速度和路径。移动实验使用采集时刻的 TF 将语义点投影到 `map`，通过 5 cm 体素内的类别投票累计三维语义地图。人员检测模型发布当前帧的人员候选位置，全局连续人员轨迹仍需验证移动坐标关联。

### 模型转换与单次推理性能 {#case6-npu-conversion-and-profiling}

8T（Ascend310B4）和 20T（Ascend310B1）使用 CANN 8.0.0 将同一 ONNX 分别转换为目标 SoC 对应的 OM。加入 FDCT 后，与当前室内多传感器感知有关的 25 份 OM（8T 12 份、20T 13 份）通过实际推理与 msProf 采集。PointNet++ 的几何采样计算在 CPU 预处理阶段完成，采用 GatherElements 的网络在两档 NPU 上均完成转换。

固定输入测试分别计量含主机输入输出拷贝的延迟、预载输入后的模型执行与同步延迟，以及 msProf 设备侧稳态迭代时间。三种统计均未包含传感器采集、语义后处理及显示。

<!-- pdf-figure-here -->

![8T 与 20T 的 OM 文件大小及固定输入含拷贝推理延迟](./img6/npu-conversion-fixed.png){.case6-benchmark-chart width=143mm}

*图10　OM 转换产物大小及固定输入含拷贝平均推理延迟。大小与延迟的色条量程分别为 150 MB 和 450 ms。*

<!-- pdf-figure-here -->

![8T 与 20T 预载输入执行和 msProf 整网迭代延迟](./img6/npu-resident-msprof.png){.case6-benchmark-chart width=143mm}

*图11　预载输入执行及同步耗时与 msProf 稳态迭代延迟对比。色条量程为 450 ms。*

图中 — 表示对应档位没有该产物，数值按显示精度舍入。原始数据、预热次数、测量轮数、转换失败路径和模型校验值均收录于[模型实测与选型记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)。

### 同一公开数据集的任务质量与速度 {#case6-npu-dataset-comparison}

语义分割使用类别平均交并比（mIoU），全景分割使用全景质量（PQ），雷达人员检测使用距离容差下的平均精度（AP），深度补全使用平均绝对误差（MAE）和均方根误差（RMSE）。这些指标必须在对应任务和相同数据集内比较。GPU 参考机的 RTX 5090D 使用 ONNX Runtime CUDA 执行同样本对照。评价使用 NYUv2 654 张、SUNRGB-D 5050 张、TransCG 23524 张、ClearGrasp real-test 113 张、JRDB 6920 帧及 S3DIS Area 5 的 68 个房间。ClearGrasp 使用最近邻预填充协议。

<!-- pdf-figure-here -->

![8T、20T 和 5090D 在 RGB-D 分割、深度补全、人员检测及点云分割上的精度](./img6/npu-dataset-accuracy.png){.case6-benchmark-chart width=143mm}

*图12　各感知任务的公开数据集精度与深度补全误差对比。色条长度按各组标示的量程绘制，精度越高越好，深度误差越低越好。*

各模型的推理延迟为逐样本含主机输入输出的平均值，CPU 前后处理另计。RGB-D 分割模型除 320×160 的 ESANet 外均采用 640×480 输入。

<!-- pdf-figure-here -->

![8T、20T 和 5090D 全量数据集推理延迟](./img6/npu-dataset-latency.png){.case6-benchmark-chart width=143mm}

*图13　公开数据集全量评价的逐样本平均推理延迟。色条量程为 450 ms。*

跨硬件的结果必须逐任务核对，不能统一视为数值相同。例如，DFNet 在 TransCG 上的 MAE 为 8T 12.61 mm、20T 14.12 mm；PointNet 的 S3DIS mIoU 为 8T 43.18%、20T 42.87%。ESANet 在 NYUv2 上缩小输入后，8T mIoU 从 50.31% 降至 20.90%，说明单纯追求低延迟可能明显降低识别质量。PointNet++ 在该点云数据集的分割质量比 PointNet 更高，同时需要更长的推理时间与 CPU 几何预处理。

数据协议和模型输出也会影响评价。DFNet 在 ClearGrasp 采用最近邻预填充后获得图中的误差；EMSANet NYUv2 的实例中心与软件参考存在显著数值差异，FP32 转换复测仍未解决。此处使用 SUNRGB-D 模型部署语义感知，其精度和全景质量已有完整数据集评价。相关协议和异常详情见文档 15。

### FDCT 深度补全的跨平台实测

FDCT 采用 1250779 个模型参数，输入为 Float32 RGB 张量 `[1,3,240,320]`（像素归一化至 0～1）和米制深度张量 `[1,1,240,320]`（缺失值为 0），输出为 `[1,240,320]` 米制深度。使用作者发布的 TransCG 权重及固定源码版本完成 ONNX 导出，并结合权重形状与论文设计恢复三个 Shortcut Fusion 模块的结构。原始训练网络的无参数算子配置仍有待源码核实。两档 NPU 的 ATC 转换和 PyACL 实际推理通过，OM 大小均约 4.825 MB，ONNX 大小 5.048 MB。模型来源、转换过程和校验值详见文档 15。

固定输入数值对照使用同一 PyTorch 参考输出，每个平台预热 20 次，执行 200 次并重复 3 组。下表的数值误差单位为米，延迟单位为 ms。8T 与 20T 使用 CANN 8.0.0，RTX 5090D 使用 ONNX Runtime 1.24.4 CUDA。

| 平台 | 最大绝对误差 | 平均绝对误差 | 余弦相似度 | 含拷贝均值 | 预载执行均值 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ascend310B4（8T） | 0.002939 | 0.000489 | 0.99999905 | 83.733 | 83.160 |
| Ascend310B1（20T） | 0.002939 | 0.000489 | 0.99999905 | 58.397 | 56.085 |
| RTX 5090D（CUDA） | 0.000004 | 0.000000228 | 1.00000000 | 2.537 | 2.445 |

为比较 DFNet 和 FDCT，先采用共同的 0.3～1.0 m 最近邻预填充协议，再保留 FDCT 原始 0.3～1.5 m 米制深度及缺失值进行复验。下表每格依次为透明区域逐图平均 MAE、RMSE（mm）及含拷贝推理均值（ms）。

| 数据集与输入协议 | 8T | 20T | RTX 5090D |
| --- | --- | --- | --- |
| TransCG 预填充 23524 张 | 22.27 / 27.47 / 83.900 | 22.27 / 27.46 / 60.139 | 22.32 / 27.51 / 2.578 |
| ClearGrasp 预填充 113 张 | 22.49 / 28.82 / 84.022 | 22.49 / 28.82 / 60.467 | 22.52 / 28.83 / 5.052 |
| ClearGrasp 无预填充 113 张 | 24.82 / 31.69 / 84.069 | 24.82 / 31.69 / 60.575 | 24.75 / 31.63 / 4.805 |
| TransCG 原始输入 104 张 | 18.41 / 26.01 / 84.194 | 18.41 / 26.01 / 60.320 | 18.40 / 25.97 / 4.995 |
| TransCG 原始输入先导 20 张 | 8.71 / 13.50 / 83.859 | 8.71 / 13.50 / 60.961 | 8.72 / 13.51 / 15.212 |

TransCG 全量批次中 23441 张具有透明区域有效真值。三平台的共同协议 REL 分别为 0.04690、0.04688、0.04700，δ1.05 分别为 61.77%、61.79%、61.59%。原始输入的 104 张来自官方 52 个测试场景，每场景两张，20 张先导数据规模更小。两个子集误差应结合各自样本与掩膜解释。

共同协议下 FDCT 在 8T、20T 的 TransCG MAE 均为 22.27 mm，DFNet 分别为 12.61 mm 和 14.12 mm；FDCT 的推理时间由 DFNet 的 114.750 ms、86.592 ms 降至 83.900 ms、60.139 ms。ClearGrasp 预填充协议中 FDCT 的 MAE 为 22.49 mm（两档一致），比 DFNet 的 26.65 mm、23.67 mm 更低。对教学选型而言，DFNet 和 FDCT 应结合目标距离、缺失深度输入、误差及延迟共同评价。

FDCT 的 msProf 稳态迭代时间为 8T 83.479 ms、20T 56.250 ms，加速 1.48 倍。Conv2D 累计时间从 28.945 ms 降至 15.019 ms，AI Vector 从 54.357 ms 降至 28.547 ms；20T 的 BARRIER 同步等待为 12.448 ms，占稳态迭代时间约 22.1%。两档均未记录 AI_CPU 任务。以上测量来自独立 8T/16 GB、20T/24 GB 开发板及 CUDA 参考机的离线实验。

### 为什么理论算力与模型加速比不同 {#case6-npu-msprof-analysis}

20T 与 8T 的标称算力之比为 2.5，整网执行期间还包含向量计算、片内外数据搬运和任务同步。实际 msProf 的 8T/20T 对照显示，含 FDCT 在内的九组当前感知模型配置在 20T 上加速 1.32～2.12 倍，而 PointNet++ 的两个 20T OM 均略慢。只有在相同模型、输入和任务形态下才能用这些比值讨论硬件效果。

<!-- pdf-figure-here -->

![8T 与 20T 的 Conv2D 和 AI Vector 类任务耗时对比](./img6/npu-operator-time.png){.case6-benchmark-chart width=143mm}

*图14　Conv2D 与 AI Vector 类任务耗时对比。色条量程为 225 ms。*

<!-- pdf-figure-here -->

![BARRIER 累计耗时、整网占比及实际加速倍数](./img6/npu-barrier-speedup.png){.case6-benchmark-chart width=143mm}

*图15　BARRIER 同步开销与整网实测加速比。四列色条量程分别为 30 ms、30 ms、30% 和 2.5 倍，虚线对应理论算力倍率 2.5。*

主要瓶颈有三类。第一，卷积和向量运算的加速比例不同，数据布局转换与搬运同样占用时间。第二，BARRIER 同步等待在 20T 的多个网络中明显增加，例如 DFNet 的累计等待约 21.5 ms，占整网延迟约 25.9%。当前香橙派 20T 固件及 CANN 调度的具体影响仍需控制变量实验确认。第三，PointNet++ 的 8 个 Expand 任务由 AI CPU 执行，在 20T 上耗时增加，抵消了卷积和向量加速。

分析 msProf 时应将算子时间、任务同步和整体迭代时间区分开，再解释实际加速比；存在重叠的时间区间需要按设备时间线对齐。完整算子级记录与测量口径见文档 15。

### 静态实车感知方案与资源验证 {#case6-npu-final-selection}

静态实车联调首先选择 EMSANet SUNRGB-D 640×480 和 DR-SPAAM，分别验证物体实例与人员感知能力，也检验两个推理进程共享 NPU 的资源开销。移动建图时的模型选择还需要结合后面的实车对照。

EMSANet 能同时输出类别与实例，适合实物语义建图；DR-SPAAM 利用时序信息进行人员检测，适合作为轨迹跟踪器的观测来源。只要求类别语义时，可换成 ESANet；仅需单帧雷达人员检测时，可选择延迟较低的 DROW3。DFNet 和 FDCT 用于近距离深度补全，PointNet 和 PointNet++ 用于三维点级语义与关键帧分析。这些辅助任务按需启用。

静态联调已在 8T/8 GB 实车上运行。RGB-D 相机采集分辨率为 320×240，预处理到模型固定分辨率，语义体素为 5 cm。两个推理工作进程各自执行 CPU 前后处理，使用同一 NPU 的共享执行锁，每种模型最多一个在途请求。目标频率为 EMSANet 0.5 Hz、DR-SPAAM 1 Hz，实测分别达到 0.493 Hz 和 0.969 Hz。65 秒联合感知实测 CPU 平均 49.46%、NPU AICore 抽样均值 27.83%、最低可用 RAM 4613 MiB。

开启桌面 RViz2 的 60 秒静态联合感知测试中，实车 CPU 平均占用 55.26%，最低可用内存 4551 MiB。8T 在此条件下仍有内存余量。其他显示方式及实时 SLAM 的独立资源测试见工程文档 22。后面的七轮移动实验进一步观察单模型与导航联合运行的资源上限，实车物体位置精度和人员轨迹精度仍需独立标注验证。

### 静态语义地图操作与观察 {#case6-npu-static-slam}

实验模型使用[教材公开模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6) 中的 8T OM。`models/manifest.json` 记录文件摘要，下载器默认使用 `hf-mirror.com`，`vision/semantic_models.py` 在加载时核对字节数和 SHA-256。模型按各自上游使用条款使用，独立发布复现仍需板端验收。

静态实车联调须先完成传感器驱动和 ROS 2 Humble 环境准备，确认原导航与运动控制进程已经停止、小车停驱。由教师准备两份指定 8T 模型后检查：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/download_models.py --list
python scripts/download_models.py --model emsanet --tier 8T --check
python scripts/download_models.py --model dr-spaam --tier 8T --check
```

如果缺少模型，可使用 `python scripts/download_models.py --model emsanet --tier 8T` 从教材公开模型仓库下载指定模型，再执行离线检查。其他模型同样支持按模型名独立下载，例如 `--model dr-spaam --tier 8T` 或 `--model fdct --tier 8T`。镜像未同步时，在下载命令前执行 `export HF_ENDPOINT=https://huggingface.co`。先使用现有导航入口进行禁驱语义实验，每次选择一种模型：

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --depth-width 320 \
  --semantic-model emsanet --rgb-preview --check-seconds 90
```

电脑端启动 RViz2：

```bash
bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10
```

在电脑端查看 `Live map`、`Semantic voxels`、`Semantic objects`、`Model preview` 与 `Astra S live RGB`。在开发板另一终端使用前面的 ROS 域配置查询 `/perception/semantic_points` 的发布者和频率，通过会话资源记录观察 CPU 和内存占用。NPU 管理工具安排在独立性能测试阶段使用。结束前一会话后，将模型参数改为 `dr-spaam`，观察 `Person tracks` 显示中的逐帧人员候选点。RGB-D 模型可用 `fusion`、`depth` 或 `lidar --perception-rgbd`，人员检测模型要求 `lidar` 或 `fusion`。模型切换后重新开启 RViz2，以清除上一轮地图中保留的显示对象。

若要在停放的小车上观察固定雷达坐标中的短期人员轨迹，可结束所有导航会话，使用专门的静态对照入口（会话目录必须是新目录）：

```bash
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/classroom-semantic-compare 90 emsanet dr-spaam
```

该脚本自行设置 ROS 域 0、仅本机通信和 Cyclone DDS 配置，按模型分别进行纯传感器测试，固定时长后清理本轮进程，不启动底盘驱动。测试时电脑可使用 `bash ros2/rviz/run_live.sh --semantic-static board-user@192.0.2.10`，通过 SSH 只读转发观察静态语义结果。此模式采用固定地图坐标系，实时 SLAM 地图叠加及资源联合实测的既有记录见文档 22。下一节进一步记录移动导航与单模型三维地图的实测结果。

教师应指导学生分别记录公开数据集精度、推理延迟以及实车话题频率、资源占用和物体位置误差，并解释为什么显示中的人员候选数不能作为真实人数。完整的模型校验值、各轮实测结果及原始报告索引见[模型测试与选型记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)和[实车语义建图记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/22-r550-semantic-mapping-and-dynamic-tracking.md)。

FDCT 已接入统一模型切换接口。可按以下参数在停车状态开展后续透明物体深度补全实验，先核验本地 OM 文件，再启动禁电会话。

```bash
python scripts/download_models.py --model fdct --tier 8T --check
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-width 320 \
  --semantic-model fdct --semantic-hz .125 --octomap-resolution .05 \
  --octomap-hz .5 --rgb-preview --check-seconds 90
```

FDCT 仅将缺失测量且预测位于 0.3～1.5 m 的像素作为辅助补全点，分别记录实测深度和预测来源，物理避障继续使用实测传感器。以下实车七种模型的图表对应新增 FDCT 之前的采集轮次，新增的八模型同场景静态对照和 FDCT 移动实测见后文。

### 移动三维建图与七种模型对照 {#case6-mobile-3d}

本案例先在板端使用 OctoMap 维护占据体素，之后增加电脑端 Open3D 连续表面重建。两者的运行位置和结果不同：前者由开发板 CPU 维护占据状态；后者将实测 RGB-D 和采集时刻位姿传给电脑，融合为三角网格。激光雷达、轮式里程计与 IMU 仍用于定位和导航，模型在板端 NPU 上按需单独运行。

以下命令是较早的 320×240、5 cm 板端 OctoMap 对照配置，保留以说明原实验条件，并非图16的 Open3D 配置。后续融合导航联合运行出现过 SSH 和 ICMP 同时失联；复现该联合配置前应完成故障排查与稳定性复验，移动任务由教师现场监护：

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --perception-rgbd --perception-3d --rgb-preview \
  --localization wheel-imu --depth-width 320 \
  --octomap-resolution 0.05 --octomap-hz 0.25 \
  --semantic-model esanet --semantic-hz 0.25 \
  --explore-radius 2.5 --max-explore-goals 2 --supervised
```

依次将 `--semantic-model` 设置为 `esanet`、`emsanet`、`dfnet`、`drow3`、`dr-spaam`、`pointnet` 和 `pointnet2`。每轮独立建图，结束后回到标记原点。RViz2 中开启 `OctoMap 3D occupancy`、`Semantic voxels`、`Semantic objects`、`Person tracks` 和图像预览，可从三维视角观察空间结构和模型输出。输出文件 `final.bt` 是三维占据地图，RGB-D 与点云模型另外保存 `semantic_map.ply` 和体素类别统计。DFNet 将实测与补全预测点分别着色，DROW3 和 DR-SPAAM 显示逐帧人员候选。

早期 5 cm OctoMap 对照的完整模型数据保留在工程记录中，不对应图16或后文的 Open3D 网格。8T 实车各轮采用同一房间、配置和起点标记，但路径可能不同。模型更新率由实际发布时间计算，ACL 延迟包含主机输入输出拷贝；DROW3 和 DR-SPAAM 输出的是人员候选。

![PointNet 2 cm Open3D 移动网格与点级语义](./img6/r550-mobile-2cm-pointnet.png){.case6-textbook-figure}

*图16　PointNet 与 Open3D 的 2 cm 移动建图实测：几何表面由 RGB-D 融合，彩色区域关联局部点云类别预测，青色曲线为运动轨迹。*

![R550 实车二维导航地图及运动轨迹](./img6/r550-semantic-mobile-maps.png)

*图17　较早的 5 cm 板端 OctoMap 七轮实验的二维导航地图与轨迹，与图16并非同一批次。黑色为占据、白色为空闲、灰色为未知，橙线为 SLAM 位姿轨迹。*

图16来自 2026 年 12 月 21 日 PointNet 移动会话：电脑融合 89 帧，完整网格 39723 个三角面；17 次 ACL 推理均发布，含拷贝均值 53.63 ms。灰色表面不代表模型确定的背景类别，着色也不能直接证明类别正确。较早的七模型拼图中，黄色圆柱属于 DROW3 和 DR-SPAAM 的人员候选显示标记，高度是标记尺寸，并非 PointNet 生成的物体，也不能作为真实人数。

图17 对应的旧实验中，七轮均完成两个探索目标并返航，但自主探索选择的路径可能不同。PointNet++ 返航时发生一次 SLAM 坐标修正，程序将前后两阶段点云分别保存，不能直接合并比较。旧实验的 CPU 接近满载，PointNet++ 几何前处理平均耗时 6.67 s。NPU 利用率来自离散抽样，短时推理可能落在采样间隔内，因此 0% 的均值仍可能伴随有效推理。

测量采用 Ascend310B4 / 8T / 8 GB 实车及 CANN 8.0.0。会话索引和完整统计见[导航集成实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。

### 七种模型的性能差异与三维建图选型 {#case6-mobile-model-selection}

#### 推理时间为什么与地图更新速度不同

在小车上，推理只是语义建图的一道工序。相机和雷达数据需要经过 CPU 预处理、ACL 输入输出拷贝与模型执行、CPU 后处理，再完成坐标变换、体素累计和消息发布。模型输出从采集到发布的时间可表示为

$$
T_{\mathrm{total}}=T_{\mathrm{pre}}+T_{\mathrm{ACL}}+T_{\mathrm{post}}+T_{\mathrm{other}}
$$

其中 $T_{\mathrm{other}}$ 包含采集后的等待、进程间传输、桥接和发布等剩余开销。RViz2 接收并渲染还需要额外时间。早期 5 cm OctoMap 轮次设置 0.25 Hz，意味着相邻调度请求至少间隔 4 s。下表只对应该历史轮次，按有效发布帧拆分，不能与 2 cm Open3D 移动表混用。

| 模型 | CPU 前处理 ms | ACL 含拷贝 ms | CPU 后处理 ms | 采集至发布 P95 s | 运动阶段最低可用 RAM MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| ESANet | 317.4 | 896.2 | 2366.0 | 7.97 | 4965 |
| EMSANet | 300.8 | 794.2 | 4314.5 | 9.51 | 4886 |
| DFNet | 187.4 | 155.5 | 281.9 | 3.21 | 5276 |
| DROW3 | 707.7 | 376.6 | 389.1 | 4.62 | 5264 |
| DR-SPAAM | 535.5 | 705.7 | 320.8 | 3.92 | 5156 |
| PointNet | 573.9 | 52.3 | 47.7 | 3.92 | 5283 |
| PointNet++ | 6673.5 | 257.9 | 55.0 | 11.89 | 5207 |

前三列为均值，P95 表示已发布帧时延的第 95 百分位。前后处理和 ACL 计时来自工作进程，P95 来自桥接节点的采集时间戳与发布时间，二者的统计口径不同。运动 CPU 均值在七轮中均达到 97.18%～99.33%，最低仍有约 4.8～5.2 GiB 可用 RAM，表明本轮持续计算负荷主要集中在 CPU。相近的 CPU 使用率也意味着难以仅通过总 CPU 百分比量化某一网络额外增加的负荷。应结合分阶段计时分析瓶颈。设备侧 NPU 内存抽样峰值为 4734～5110 MiB，包含运行时及设备已占用内存。NPU 利用率为离散抽样，较短的执行过程可能没有被采到，动态运行中的 ACL 时间还包含共享资源等待及主机拷贝。

静态单模型实验中 ESANet、EMSANet 的后处理均值分别约为 0.33 s 和 0.74 s，移动实验中分别增加到 2.37 s 和 4.31 s。优化后的 PointNet++ 静态前处理为 1.10 s，移动时增加到 6.67 s。两类实验的调度频率、实际输入和其他 CPU 任务有差异，这些测量反映了整车运行时的额外处理负荷，无法据此定量分离 ROS 2、SLAM、OctoMap 或单个模型的竞争开销。

#### RGB-D 分割模型的类别与实例建图取舍

**ESANet** 通过两个编码器分别提取颜色与深度特征，在多尺度层级逐步融合，再由语义解码器恢复像素类别。深度特征有助于区分颜色相近但空间位置不同的墙面、地板和家具。像素分类结果可以直接与有效深度配对并反投影为三维语义点。在早期 5 cm OctoMap 实验中，墙、地板、柜子等形成类别区域，累计 11203 个类别体素，更新率为 0.192 Hz。其优点是输出结构简单，学生容易理解像素到三维语义体素的过程。局限是同类物体共享同一类别，无法获得独立实例编号。SUNRGB-D 全量评价的 8T mIoU 为 48.18%，ACL 含拷贝延迟为 182.96 ms；移动运行中后处理升至 2.37 s，涉及像素分类、深度投影、采样和预览编码。适合本案例的默认移动类别语义建图。网络结构见[ESANet 论文](https://arxiv.org/abs/2011.06961)。

**EMSANet** 延续 RGB-D 共享特征提取，在语义解码之外增加实例中心、像素偏移、朝向和场景分类等输出。体素仍按语义类别累计，实例输出还需通过中心匹配、分组及三维点统计获得物体范围。在早期 5 cm OctoMap 实验中可见家具实例框和编号，累计 9787 个类别体素。它在相同 SUNRGB-D 数据集上的 mIoU 为 47.99%，与 ESANet 相差约 0.19 个百分点，同时提供 PQ 49.79% 的全景分割结果。代价是模型产物由约 96.47 MB 增至 130.60 MB，数据集含拷贝推理均值由 182.96 ms 增至 224.41 ms。本轮移动 ACL 均值虽低于 ESANet，后处理却增加到 4.31 s，超过 4 s 请求周期，实际更新率降至 0.152 Hz，发布时延 P95 达 9.51 s。两轮自主路径、帧内容与 CPU 竞争情况不同，移动 ACL 时间的排序与固定输入排序不能直接等同于网络结构的快慢。需要观察同类家具的独立实例或进行物体清单实验时，优先选择 EMSANet，宜停车观察或低频采集关键帧。网络结构见[EMSANet 论文](https://arxiv.org/abs/2207.04526)。

两种模型的类别体素总数还受观测路线影响。ESANet 本轮实际路程 4.642 m，EMSANet 为 2.178 m，后者的体素数较少无法单独归因于网络精度。两者在小车上均没有真实逐像素标注，RGB-D 投影误差也受深度有效性、相机标定及定位影响。

#### 深度补全模型的适用距离

**DFNet** 使用带跳跃连接的 U-Net 编码解码结构，通过密集卷积块和各尺度的原始深度信息恢复缺失区域。它输出连续深度值，能够帮助补充透明物体等难以直接获得有效深度的表面。8T 的 TransCG 全量评价 MAE 为 12.61 mm、含拷贝推理均值 114.75 ms；3.21 s 的实车发布时延 P95 也相对较低。然而本案例的部署适配器限定 0.3～1.0 m 实测深度，39 次处理请求中仅 7 次有效（17.9%），其中累计只得到 1 个预测像素。早期 5 cm OctoMap 实验的 3274 个累计体素含 3273 个实测体素和 1 个预测体素，绝大部分来自原相机深度。较快的网络执行无法抵消场景距离与输入合同不匹配的问题。应将 DFNet 用于已布置近距离透明或反光目标的独立补全实验，保留测量与预测来源的区别，再通过外部距离量测评价补全误差。网络结构见[TransCG 与 DFNet 论文](https://arxiv.org/abs/2202.08471)。

#### 两种人员检测模型的时序条件

**DROW3** 将二维距离扫描划分为局部距离窗口，经一维卷积提取特征，回归候选人员中心和置信度。当前适配器统一重采样为 1091 束，在 CPU 完成窗口构造及候选合并，再把位置投影到地图。旧版 5 cm OctoMap 拼图中的黄色圆柱表示人员候选，圆柱的三维高度来自显示标记的尺寸设置。DROW3 在 JRDB 全量评价中 AP@0.5 m 为 82.86%，含拷贝推理 363.28 ms；移动时 ACL 均值 376.6 ms，发布频率 0.242 Hz，接近设定的 0.25 Hz。单帧模型无跨帧记忆依赖，适合本轮低频移动人员候选展示，但遮挡与相似家具轮廓可能产生错误候选。网络原理见[DROW 人员检测论文](https://arxiv.org/abs/1804.02463)。

**DR-SPAAM** 在局部扫描特征上增加空间注意力和递归记忆，通过相邻扫描的特征关联增强连续人员检测。JRDB AP@0.5 m 为 84.85%，比 DROW3 高 1.99 个百分点，但含拷贝推理也增至 426.28 ms。本轮移动 ACL 均值 705.7 ms，发布频率 0.249 Hz。两轮平均候选数分别为 9.71 和 8.84，实际人员数量未知，候选数差异须通过标注确定误检、漏检和定位误差。尤其需要注意 `semantic_static_worker.py` 中的记忆重置条件，扫描间隔达到 2.5 s 时，网络重新初始化记忆。复核本轮 32 帧日志，31 次相邻扫描间隔为 2.84～5.75 s，中位数 4.00 s，由此可知每次调用均满足初始化或重置条件。本轮只能观察它的低频人员候选输出，不能由此证明连续时序特征的增益。希望讲解其时序能力时，应优先使用静止雷达模式下实测接近 1 Hz 的设置，检查时间间隔与状态连续性，再评价跟踪效果；移动坐标中的连续人员轨迹仍须专项验证。网络原理见[DR-SPAAM 论文](https://arxiv.org/abs/2004.14079)。

两种雷达网络均只有人员检测结果，蓝色 OctoMap 仍由 Astra S 实测深度生成。人员候选的位置和高度标记、三维几何地图与物体类别分割分别反映不同能力，应采用各自的评价指标。

从算子角度还可以解释一个容易忽略的现象。DROW3 的 8T OM 约为 3.37 MB，虽然小于 ESANet 的 96.47 MB，但是它针对 1091 个局部扫描窗口执行密集卷积。8T 固定输入的 msProf 整网迭代时间为 361.09 ms，其中 Conv2D 任务累计 202.31 ms。DR-SPAAM 还显式传入和返回形状为 $1\times1091\times256\times14$ 的记忆特征，单份 FP32 状态约 15.64 MB，因此状态处理也增加了计算与数据传输需求。衡量模型速度时需要同时关注算子工作量、中间张量及数据布局，而模型文件大小主要反映部署资产规模。

#### 点云分割模型的局部几何成本

**PointNet** 直接对点的 XYZ、颜色和归一化坐标进行共享逐点网络计算，使用对称最大池化获得一个点块的全局特征，再结合逐点特征预测 13 类室内语义。没有显式的多层邻域查询，因而 ACL 执行速度较快。本轮 ACL 均值仅 52.3 ms，更新率 0.226 Hz，累计 5989 个三维类别体素。其缺点是单次全局池化对细粒度邻域关系的建模有限，当前 CPU 预处理从有效深度点选取一个 1 m 平面点块并采样至 4096 点，因此点云模型的着色范围受到采样范围限制。8T 的 S3DIS Area 5 mIoU 为 43.18%，含拷贝延迟 42.47 ms/块。若教学目标是直接理解三维点云分割、体验快速 NPU 推理和点级类别映射，PointNet 更适合移动演示。网络原理见[PointNet 论文](https://arxiv.org/abs/1612.00593)。

**PointNet++** 将 PointNet 扩展为分层局部特征提取网络，按不同尺度采样中心、搜索球形邻域并逐层聚合，再通过邻居插值将特征传播回原始点。局部建模提升了 S3DIS Area 5 mIoU 至 52.88%，比 PointNet 提高 9.71 个百分点。模型在当前移植中需要 CPU 准备四层几何索引、偏移与插值共 16 路张量，再由 NPU 完成分割网络计算。因此它的 OM 仅约 2.65 MB（PointNet 约 7.66 MB），实车运行却更慢。移动时 CPU 前处理均值达到 6.67 s，占前处理、ACL 和后处理三项合计约 95.5%；实际更新率 0.121 Hz，为七个模型中最低。在早期 5 cm OctoMap 实验中，SLAM 坐标修正使累计点云形成两个地图段，前段 3822 个、新段 381 个体素。分段保护与模型分类精度属于不同现象。PointNet++ 的优势更适合停车采集或离线处理关键帧，学生可在相同点块上与 PointNet 比较边界细节和 mIoU。网络原理见[PointNet++ 论文](https://arxiv.org/abs/1706.02413)。

#### 按任务启用模型的最终建议

以下建议基于早期纯雷达导航与独立 RGB-D OctoMap 测试，只用于理解各模型的适用任务。后续融合导航联合运行曾发生失联，复现该联合配置需先完成稳定性复验；每次只启动一种模型。

| 教学任务 | 首选模型 | 选型依据与运行方式 |
| --- | --- | --- |
| 移动室内类别语义地图 | **ESANet** | SUNRGB-D 类别精度接近 EMSANet，累计类别地图较直观，按本轮 0.25 Hz 请求启动。 |
| 家具实例与空间范围展示 | **EMSANet** | 可提供实例、朝向与场景信息，优先停车或低频关键帧。 |
| 低频移动人员候选显示 | **DROW3** | 单帧推理更轻，无跨帧状态间隔要求，适合当前 0.25 Hz 移动对照。 |
| 连续人员检测与轨迹教学 | **DR-SPAAM** | 在连续扫描下具备时序优势，使用静止雷达约 1 Hz 的方案，并核查记忆状态连续性。 |
| 近距离透明物体深度补全 | **DFNet** | 在有效深度满足 0.3～1.0 m 合同时独立启用，验证预测深度误差。 |
| 透明物体深度补全对照 | **FDCT** | 0.3～1.5 m 原始米制深度与缺失值协议，透明物体静态补全及实车建图通过。 |
| 移动三维点级语义 | **PointNet** | ACL 均值最短，适合稀疏关键点着色与点云分割入门。 |
| 静态或离线精细点云分割 | **PointNet++** | 同数据集分割精度更高，接受较大的几何预处理时间。 |

可先在停车条件下运行 ESANet 观察室内三维类别地图，再切换 PointNet 比较直接点云分割的运行特点；如果需要完整物体实例信息，增加 EMSANet 静态观察。人员检测选择 DROW3 或 DR-SPAAM 取决于实际扫描间隔，DFNet 与 PointNet++ 作为独立专题。由于各单模型移动实验中 CPU 已接近饱和，7 个网络同时开启的运行能力需要重新实测。复现后续融合导航组合前，还需先完成该组合的稳定性复验。

## 高分辨率三维语义重建与快速实车验证 {#case6-hd-semantic-mesh}

前述历史对照采用 320×240 深度和 5 cm OctoMap，占据体素适合观察空间障碍。图16展示了后来的 2 cm Open3D 网格。本节先讲解 Open3D 和 1 cm ESANet、EMSANet 独立测试，七模型 2 cm 移动结果另见后文；这些轮次的采样频率和路线不同，不能混为同一次测试。

### 从深度像素到彩色三角网格

Open3D 是处理三维数据的开源软件库，提供点云、三角网格、坐标变换和 RGB-D 融合等功能。在本案例中，它负责将多帧深度测量组织为表面网格；它不是 SLAM 定位器、语义分割模型或导航控制器。SLAM 提供相机位姿，Open3D 根据位姿融合几何，昇腾 NPU 模型补充类别或实例，RViz2 最终订阅并显示这些结果。板端 OctoMap 的占用体素与电脑端 Open3D 网格服务于不同目的，不能把网格三角面数当成障碍物数或模型准确率。

程序实现位于 `ros2/rviz/mesh_fusion.py`：它接收 RGB-D、相机内参和采集时刻位姿，使用 `ScalableTSDFVolume` 累计测量，提取网格后将类别和实例结果关联到顶点。电脑 Docker 的 `ros2/rviz/Dockerfile.mesh` 安装 `open3d-cpu==0.19.0`；这一课堂实现使用电脑 CPU，不能把电脑计算时间或内存记为 310B NPU 资源。默认显示网格经过简化，保存的完整 PLY 与 RViz2 可见面数也不是同一指标。

水平安装的 Astra S 保持原位，采集 640×480 的配准彩色图像和毫米深度。后文早期 1 cm 移动对照的相机采集配置为彩色 15 Hz、深度 30 Hz；现行启动脚本的默认采集设置和发布步长应以实际配置与话题测量为准。激光雷达、轮式里程计与 IMU 继续负责定位和导航，利用相机内参与采集时刻的地图到相机变换，将不同视角的深度测量统一到地图坐标系。只融合标称测距范围 0.4～2 m 内的深度，完整使用每个有效深度像素。

电脑端 Docker 中运行 Open3D 的 `ScalableTSDFVolume`。截断有符号距离场（TSDF）在 1 cm 体素中累计表面附近的距离观测，截断距离取 3 cm，多帧加权融合后通过 Marching Cubes 提取零距离等值面，得到包含顶点颜色的三角网格。1 cm 是体素采样间隔，实际精度还受深度噪声、相机标定及定位漂移影响。水平相机看不到的物体背面、顶面和遮挡区域需要新的观察视角。当前网格可以描述连续的可见物理表面，完整闭合实体仍需要更多观测。[Open3D RGB-D 融合示例](https://www.open3d.org/docs/release/tutorial/pipelines/rgbd_integration.html)

#### 区分 1 cm 建图与融合导航稳定性

1 cm Open3D 重建已有独立实测，不应与后续融合导航的失联混为一谈。停车建图实验使用 640×480 RGB-D、1 cm TSDF，电脑实际融合 130 帧、约 2.619 Hz，得到 4364 个完整三角面；底盘驱动和 Nav2 均未启动，板卡未失联。该次相机组件退出超时，脚本执行强制清理，因此几何结果成立，但不能将收尾记为完全正常。另一次纯激光导航配合独立 1 cm 桌面重建的移动会话，ESANet 完成两目标和自动返航，退出码为 0，完整网格 237945 个三角面。两个实验的条件不同，均不证明之后融合导航配置已稳定。

后来测试的是同时运行激光定位、Nav2、RGB-D、ESANet 和电脑网格显示的另一条融合链路。禁运动复验中，电脑已生成网格，随后开发板 SSH 与 ICMP 同时中断，属于该联合配置的稳定性失败。RGB-D 数据量、打包传输及板端同步计算带来的资源压力是重点排查方向：在一组停车测试中，压缩后 RGB-D 数据包的平均大小由约 617 kB 降至约 119 kB；不同轮次的场景和配置也有变化，不能仅凭这一对照断言失联由数据量单独造成。串口内核日志、供电和有线网络对照仍需补充。该问题不推翻前述独立 1 cm 建图结果，也不应把独立建图的成功等同于融合导航已通过长期稳定性验收。

语义融合借鉴 [SemanticNDT](https://github.com/TUI-NICR/semantic-mapping) 的跨帧类别统计与 [PanopticNDT](https://github.com/TUI-NICR/panoptic-mapping) 的实例关联方法。ESANet 的语义像素通过对应深度投影至三维空间，在语义体素内跨帧投票，再将类别赋予邻近网格顶点。EMSANet 进一步根据可见三维体素交并比及匈牙利匹配关联跨帧实例。这里复用 Open3D 的 TSDF 几何算法，采用适合教学的语义与实例关联实现。

板端只负责传感器、导航、NPU 推理及 RGB-D 数据打包。初始实测采用 3 Hz 几何采集目标、0.25 Hz 语义请求和 6 s 网格刷新间隔；经后续资源审查，快速课堂模式默认调整为 0.75 Hz 几何请求、0.125 Hz 模型请求和 3 s 网格刷新间隔。RGB 纹理采用 JPEG（质量 90），16 位深度使用无损 zlib 压缩，模型输入保持原始数据。电脑端简化到至多 16000 个显示三角面，同时保存完整 PLY。在模型预览窗口中显示实时类别，模型结果过期时使用最新 RGB。这样可独立观察几何更新与语义更新。后续静态复验获得网格，但联合 RGB-D、ESANet 和 RViz2 的另一轮禁电复验发生失联，长期稳定性尚未通过。

停车场景中，一轮使用 JPEG 彩色与无损深度并关闭独立 RGB 预览的 ESANet 测试，平均数据包由另一轮的约 617 kB 变为 119 kB，实际融合率由 0.738 Hz 变为 2.516 Hz，板端整机 CPU 均值由 69.97% 变为 58.97%。多项配置和观测条件发生变化，这些差异不能全部归因于压缩。进一步将 EMSANet 的 TSDF 体素从 1.5 cm 缩小到 1 cm，固定位置网格三角面由 1586 增至 4364，实际融合率由 2.578 Hz 增至 2.619 Hz，整机 CPU 均值由 62.75% 变为 62.06%。主平面拟合内点 RMS 分别为 1.94 mm 和 2.18 mm，说明表面自身的平面一致性接近。由于缺少外部三维真值，不能由这个数值获得绝对尺寸误差。

### 快速移动采集与自动返航

以下命令保留对应历史试验的复现方法，不表示当前组合已通过长时间稳定性验收。后续禁电复验中，联合 RGB-D、ESANet、RViz2 曾发生 SSH 与 ICMP 同时中断；原因尚未确定。先排查供电、内核和网络，完成受监护的禁运动稳定性复验，再决定是否重新进行移动任务。

先做停车验证。在电脑 WSL 的案例目录构建网格镜像，然后将 `user@board` 替换为当前板卡 SSH 地址启动静态 RViz2：

```bash
docker build -f ros2/rviz/Dockerfile.mesh -t smart-car:humble-mesh ros2/rviz
```

```bash
CASE6_MESH_RESOLUTION=.01 CASE6_MESH_DEPTH_STRIDE=1 \
CASE6_MESH_UPDATE_SECONDS=6 CASE6_MESH_MIN_DEPTH_MM=400 \
CASE6_MESH_MAX_DEPTH_MM=2000 \
bash ros2/rviz/run_live.sh --semantic-static --mesh --profile auto user@board
```

板端运行以下命令，依次观察两个模型各 60 s 的静态感知。

```bash
CASE6_STATIC_DEPTH_WIDTH=640 CASE6_STATIC_MESH_ONLY=1 \
CASE6_STATIC_SURFACE_HZ=3 CASE6_STATIC_RGBD_HZ=.25 \
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/hd-static-new 60 esanet emsanet
```

停车验证完成后，关闭静态显示。电脑端用快速演示预设启动移动显示，沿用上述 1 cm 体素与深度范围，每次自动创建独立输出目录。

```bash
CASE6_MESH_RESOLUTION=.01 bash ros2/rviz/run_live.sh --quick-2m --profile esanet user@board
```

在板端案例目录采集独立雷达参考，实验目录必须是新目录。小车车头朝向客厅，身后有可拟合的直墙。

```bash
demo=ros2/src/ascend_r550_navigation/semantic_mobile_compare.sh
r=docs/evidence/8T/driver/nav/quick2m-new
bash "$demo" --capture-origin "$r"
```

教师现场确认充电线已断开、路线畅通且能立即切断驱动后，再单独执行移动命令。

```bash
bash "$demo" --quick-2m --supervised "$r" esanet
```

在另一个板端终端进入相同案例目录并激活环境，可用 `python -B ros2/src/ascend_r550_navigation/native_room.py --return-home` 提前结束观测并请求返航。使用 `--stop` 会终止任务和驱动，紧急情况下直接切断驱动。提前返航仍需要有效定位和可通行路径。

小车基于独立雷达拟合后墙，限制探索在墙前 3 m 与起点半径 2 m 的交集内，左右沿实际自由空间行驶，避开后墙外走廊。程序完成初始转向采集与两个预选观测目标后自动返航。结束后核对零速度、任务状态与独立雷达返航误差。若原点误差超过 12 cm 或航向误差超过 8°，程序暂停下一轮，现场复位和对齐后才能继续。停止旧 RViz2 会话，使用新输出目录与 `--profile emsanet` 启动界面，保持其余参数一致，再把板端命令末尾的 `esanet` 改为 `emsanet`，使用同一个参考目录。两轮模型各自累计网格。

### 实车网格、运动与资源测量

2026 年 12 月 21 日在 Ascend310B4 / 8T 实车完成两轮快速验证。以下为各轮保留的真实 RViz2 地图截图。

![ESANet 640×480 移动三维语义地图](./img6/r550-quick2m-esanet-rviz.png)

*图18　ESANet 实车快速探索与返航后的三维地图。完整网格共 241737 个三角面，RViz2 使用简化网格显示。*

![EMSANet 640×480 移动三维实例地图](./img6/r550-quick2m-emsanet-rviz.png)

*图19　EMSANet 实车快速探索与返航后的三维地图。完整网格共 344799 个三角面，并累计 4 个关联实例编号。实例编号尚未进行物体真值验证。*

| 实测指标 | ESANet | EMSANet |
| --- | ---: | ---: |
| 导航目标 / 原生会话退出码 | 2/2，0 | 2/2，0 |
| 位姿记录时长 s | 165.3 | 193.0 |
| 实际路径 / 最大径向距离 m | 3.845 / 1.193 | 5.664 / 1.553 |
| 板端几何发布帧 / Hz | 242 / 1.632 | 294 / 1.667 |
| 电脑融合帧 / Hz | 227 / 1.514 | 251 / 1.405 |
| 电脑 TSDF 单帧积分均值 ms | 7.72 | 8.88 |
| 完整网格顶点 / 三角面 | 145665 / 241737 | 209168 / 344799 |
| 独立雷达返航偏移 / 航向差 | 10.08 cm / $-11.93^\circ$ | 9.51 cm / 4.98° |

图18和图19中，灰黑色栅格为二维雷达地图，青色曲线表示小车实际轨迹，彩色立体表面为 RGB-D 累计网格。ESANet 在左侧家具周围形成多处类别着色表面，仍可见缺面和碎片。EMSANet 的轨迹向前延伸更远，后方家具表面覆盖增加，并显示 `chair`、`clothes` 等预测类别及实例编号。细长结构、物体背面与遮挡处仍有明显空缺，灰色二维空闲区也不能用于判断三维表面是否完整。

两轮均在约 3 分钟内完成两目标与自动返航，实际行驶范围符合设定限界。ESANet 返航航向差超出 8° 门限，现场重新对齐后才启动 EMSANet。由于自主导航根据每轮激光自由空间选点，EMSANet 路径长约 47%，融合帧多约 11%，完整三角面多约 43%。TSDF 几何来源相同，面数主要随路径、可见表面及观测密度变化。当前尚无等轨迹、等帧数的三维真值对照。

| 推理与资源指标 | ESANet | EMSANet |
| --- | ---: | ---: |
| 推理尝试 / 有效发布 / 过期丢弃 | 23 / 22 / 1 | 17 / 6 / 11 |
| 全部尝试 ACL 均值（含拷贝）ms | 1185.6 | 1467.0 |
| 有效发布帧 CPU 前处理均值 ms | 567.6 | 492.7 |
| 有效发布帧 CPU 后处理均值 ms | 3768.9 | 6291.2 |
| 有效语义发布 Hz | 0.144 | 0.030 |
| 板端整机 CPU 均值 % | 75.29 | 75.29 |
| 板端三可用核 CPU 均值 % | 99.98 | 99.99 |
| 板端最低可用 RAM MiB | 4592 | 4546 |
| npu-smi 内存峰值 MiB | 4326 | 4365 |
| 电脑容器 CPU 均值 / 峰值 % | 165.02 / 231.29 | 172.56 / 276.77 |
| 电脑容器内存均值 / 峰值 MiB | 561 / 761 | 686 / 994 |

板端整机 CPU 百分比与三可用核 CPU 使用率采用不同统计分母，导航与感知可用的三个核已基本满载。`npu-smi` 的内存读数包含共享系统内存占用。电脑容器占用包含 RViz2、数据转发与 TSDF，100% 对应一个逻辑核，本轮采用 CPU 渲染。电脑积分单帧仅约 8 ms，几何实测融合约 1.4～1.5 Hz，显示更新还受到传输、网格提取和简化影响。

### 网络结构、运行瓶颈与教学选型

ESANet 的双编码器完成 RGB-D 多尺度特征融合，语义解码输出逐像素类别。EMSANet 在共享特征基础上增加实例中心、像素偏移、实例朝向和场景分类等任务，CPU 还需执行实例中心匹配、像素分组、空间投影与实例关联。实测全部推理尝试的 ACL 均值增加约 24%，有效帧后处理均值增加约 67%。板端三核饱和情况下，EMSANet 的 11 次结果因采集至发布超过 12 s 被主动丢弃，有效发布比例为 35.3%，ESANet 为 95.7%。有效语义更新率相差约 4.8 倍。若只按成功发布的帧统计 ACL 均值，EMSANet 为 1086.6 ms，ESANet 为 1160.1 ms，过期结果筛除会改变样本分布，故这里采用全部尝试均值比较推理成本。

对于快速实车教学，推荐 ESANet 作为默认类别语义重建模型，几何连续性由独立 TSDF 保证，同时获得较高的有效语义刷新率。需要辨别同类家具实例时选用 EMSANet，宜降低语义请求负荷，在停车观测点补充关键帧，后续可验证将实例分组等 CPU 后处理移至电脑的收益。两种模型都可保留相同的 640×480、1 cm 几何配置。若要评价网络对三维语义正确率的影响，可记录同一序列 RGB-D 和位姿，离线重放给两种模型，再使用真实类别和实例标注评价。详细会话、静态测量与故障诊断见[工程实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。

## 同一场景七模型静态对照与动态表面清理 {#case6-dynamic-seven-models}

### 用新的深度观测清理动态表面

当人员走过相机前方时，原始 RGB-D 数据包含人员表面。累计 TSDF 会融合这些几何测量，人员离开后可能保留历史表面。此前现场测试人员走过后，第一次自由空间过滤已剔除 10707 个网格顶点，RViz2 仍存在明显残影。原因之一是 Astra S 当前使用的 0.4～2 m 有效深度范围可能无法观测人员背后的背景，缺少可以证实旧表面已消失的新测量。

本案例借鉴 DynaSLAM 的动态语义掩码、ReFusion 的深度残差检测以及 Panoptic Multi-TSDF 的地图变化维护思路，在电脑端增加轻量级公共模块 `dynamic_surface.py`。三种方法的原理可分别参考 [DynaSLAM](https://github.com/BertaBescos/DynaSLAM)、[ReFusion](https://github.com/PRBonn/refusion) 和 [Panoptic Mapping](https://github.com/ethz-asl/panoptic_mapping)。

- ESANet、EMSANet 复用现有的人员类别预测，传输对应三维采样点，过滤显示及导出网格中的人员表面，同时排除人员类别参与常规语义投票。
- 将历史网格顶点投影到近期相机视角，比较顶点深度与原始实测深度。最近三帧中至少两帧的实测距离比顶点深度大 5 cm，且最近一次有效证据为空闲时，记录自由空间并清理对应历史表面。缺失深度一般保持未知；仅对已确认清理区域附近、满足近场条件的缺测碎片执行有限扩展。七种模型均共享此处理。
- 停车模式保留最近 8 个 RGB-D 关键帧。固定相机像素在最新三帧中至少两次有效测量接近时，获得当前背景深度。每次刷新重新融合近期一致的像素，避免短时前景在静止场景持续积累。移动模式仍使用全局累计 TSDF，并依据有效观测清理显示与导出表面，内部 TSDF 的体素直接清除尚未完成。

```mermaid
flowchart LR
    A[配准 RGB-D 与位姿] --> B[连续深度变化检测]
    A --> C[昇腾单模型推理]
    C --> D[类别、实例或人员候选]
    B --> E[三维表面更新]
    D --> E
    E --> F[Open3D 网格与 RViz2]
```

学生可以在小车停车、底盘驱动关闭时重复观察一个可移动物体。先记录背景，然后在相机前放置圆凳，待网格稳定后将其移出画面。实际 EMSANet 三阶段试验中，圆凳放置时新增 808 个距原背景最近邻超过 3 cm 的网格顶点，移除后这 808 个顶点均无 3 cm 内的匹配点。原背景 4574 个顶点中有 4012 个在移除后重新匹配（87.7%），有效深度比例由圆凳在场的 18.79% 恢复至 9.50%。本次固定视角验证证明当前显示和导出的网格能够更新移物后的表面，背景覆盖仍受测量噪声、遮挡与近期观测变化影响。

| EMSANet 停车阶段 | 原累计网格 | 自由空间过滤 | 短时背景重建 |
| --- | ---: | ---: | ---: |
| 板端整机 CPU 均值 % | 59.65 | 59.72 | 60.45 |
| 板端最低可用 RAM MiB | 5047.5 | 5047.4 | 5045.8 |
| 电脑容器 CPU 均值 % | 186.67 | 173.03 | 160.65 |
| 电脑容器内存均值 MiB | 474.08 | 431.54 | 428.86 |
| 实际融合 Hz | 2.441 | 2.117 | 2.345 |
| 电脑端单帧积分均值 ms | 7.11 | 9.19 | 9.53 |

动态几何处理主要在电脑端完成，板端 CPU 仅增加约 0.8 个百分点。三阶段网格复杂度和场景有所变化，电脑容器的 CPU、内存下降包含观测范围及地图规模变化的影响。为了验证其余五种模型的共用入口，又在隔离 ROS 2 环境中输入同一段合成深度序列。DFNet、DROW3、DR-SPAAM、PointNet、PointNet++ 五种配置均在前景存在时生成 1079 个近距离顶点，在前景移走后降至 0 个。这里的五项为几何处理回放验证，真实动态物体移除目前仅 EMSANet 完成现场专项验证。

### 相同圆凳场景的七种模型实测图

2026 年 12 月 21 日，将圆凳放在水平 Astra S 正前方的近距离有效测量范围内，保持小车停车和物体位置固定。七种模型依次单独运行，底盘驱动和 Nav2 均未启动。采用 640×480 RGB-D、1 cm TSDF、3 Hz 几何采集目标与 6 s 网格刷新间隔。RGB-D 模型语义请求为 0.25 Hz，两种雷达模型请求为 1 Hz，每轮首次有效输出后测量 30 s。

以下七张图片均来自实际 RViz2 地图视窗。红色扫描点线来自实测激光，立体表面由 RGB-D 数据融合得到。每轮使用相同启动视角配置，各截图缩放略有差异。本场景圆凳保持不动，因此可观察不同模型在同一背景上的感知区别。

![DFNet 同场景静态深度补全](../../samples/case6/docs/images/r550-static-stool-dfnet.png)

*图20　DFNet 的实测 RGB-D 表面。近距离圆凳使深度补全模型满足输入范围，当前没有产生符合条件的预测补全像素。*

![DROW3 同场景静态人员候选](../../samples/case6/docs/images/r550-static-stool-drow3.png)

*图21　DROW3 的人员候选与实测表面。圆环、编号和速度属于雷达预测结果，黄色表面表示候选附近的测量几何。*

![DR-SPAAM 同场景静态人员候选](../../samples/case6/docs/images/r550-static-stool-dr-spaam.png)

*图22　DR-SPAAM 的时序雷达感知结果。当前仍存在家具附近的候选，人员检测正确率需要真实位置标注。*

![PointNet 同场景静态点云类别](../../samples/case6/docs/images/r550-static-stool-pointnet.png)

*图23　PointNet 局部点云分割的类别着色。可见同一家具表面上的绿色、紫色预测区域和灰色未充分标注区域。*

![PointNet++ 同场景静态点云类别](../../samples/case6/docs/images/r550-static-stool-pointnet2.png)

*图24　PointNet++ 的类别着色。其层次邻域特征与 PointNet 产生不同的类别边界及着色范围。*

![ESANet 同场景静态语义重建](../../samples/case6/docs/images/r550-static-stool-esanet.png)

*图25　ESANet 的逐像素语义与三维背景融合。部分表面被人员语义证据和深度变化过滤。*

![EMSANet 同场景静态实例重建](../../samples/case6/docs/images/r550-static-stool-emsanet.png)

*图26　EMSANet 的三维实例结果，可见 `chair` 预测类别以及独立的实例编号 #1 和 #2。*

### 推理、资源与建图规模的联合评价

**表9　七模型静态感知的推理和处理时间**

| 模型 | 发布/尝试 | ACL 均值 ms | CPU 前/后处理均值 ms |
| --- | ---: | ---: | ---: |
| DFNet | 7/7 | 119.1 | 32.7/157.9 |
| DROW3 | 30/30 | 363.1 | 129.5/71.8 |
| DR-SPAAM | 31/31 | 484.1 | 125.2/72.1 |
| PointNet | 8/8 | 44.2 | 614.7/40.1 |
| PointNet++ | 7/7 | 219.9 | 1865.7/37.9 |
| ESANet | 8/8 | 338.7 | 86.2/657.0 |
| EMSANet | 8/8 | 349.7 | 96.1/1147.9 |

此轮板端整机 CPU 均值为 53.74%～63.83%，电脑容器 CPU 均值为 140.78%～206.10%，实际融合率为 1.834～2.531 Hz。逐模型内存、网格面数和过滤顶点等详细数据见[工程实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。

七轮 99 次尝试均有效发布。板端 CPU 使用率以整机为分母，电脑容器的 100% 为一个逻辑核，包含 ROS 转发、TSDF 和 RViz2 显示。最低可用 RAM 描述整机内存余量，RSS 峰值描述工作进程驻留内存，其中可能包含共享页。模型请求频率因模态而异，应结合单帧 ACL 和前后处理时间比较开销。网格统计及动态剔除数同时取决于相机观测、实时分割结果、近期帧与体素清理，无法直接作为三维几何精度或分类精度。

### 七种模型在动态三维建图中的取舍

**DFNet** 的深度补全网络可根据 RGB 与不完整的近距离深度恢复缺失测量。本轮 ACL 为 119.1 ms，整机 CPU 53.74%，是七轮中整机负载最低的配置。它不输出类别或实例，本轮有效推理 7 次，预测点始终为零，该轮 DFNet 静态网格的 10205 个三角面来自真实传感器几何。适合专门布置透明、反光物体的深度补全课程。普通客厅移动建图采用实测深度作为共同几何输入，DFNet 的预测结果独立显示。

**DROW3** 对二维激光局部窗口执行卷积和单帧候选回归，ACL 均值 363.1 ms，模型前后处理合计约 201 ms。在 1 Hz 请求下正常完成 30 次发布。DROW3 静态图中的五个候选可能包含家具误识别，候选位置本身也不能给出真实人体三维表面。它对时序状态要求较低，适合低频人员检测演示。动态表面清理由公共 RGB-D 几何模块完成。

**DR-SPAAM** 增加空间注意力和递归记忆，能够利用相邻扫描的时序关联。ACL 484.1 ms，比 DROW3 高约 33%，整机 CPU 60.64%，电脑容器约占两个逻辑核。本轮 31 次发布均有效，DR-SPAAM 静态图最终有八个人员候选。较多候选并不代表较高检测准确率。具有连续扫描条件时更适合讲解时序感知；之前 0.25 Hz 移动实验中状态频繁重置，需以实际扫描间隔验证时序优势。

**PointNet** 通过共享逐点特征与最大池化计算全局特征，ACL 仅 44.2 ms，为七轮最快。CPU 前处理约 615 ms，占模型三个计时阶段合计约 88%，选取局部点块和坐标归一化仍占主要耗时。PointNet 静态图中点块的预测结果可映射至连续网格。适合三维点云分割的快速演示，缺点是局部邻域关系表达有限，单次采样覆盖受限制。

**PointNet++** 通过分层采样、邻域查询和特征传播支持局部结构表达，前述 S3DIS 实测 mIoU 比 PointNet 高 9.7 个百分点。本轮 ACL 219.9 ms，CPU 邻域准备耗时 1865.7 ms，约为 PointNet 前处理的三倍，整机 CPU 63.83% 为七轮最高。PointNet++ 静态图中所见类别分布变化尚需三维类别真值评估。在移动导航共享 CPU 时开销进一步增大，适合静止或离线关键帧精细分割教学。

**ESANet** 的 RGB-D 双编码器与多尺度语义解码可提供连续像素类别，ACL 338.7 ms，CPU 后处理 657 ms。ESANet 静态图以类别区域展示家具与环境，同时使用人员类别证据过滤历史网格。本轮剔除 1198 个顶点，明显高于其他五种非像素人员掩码模型。语义误判可能造成固定家具缺面，未来可结合跨帧几何一致性约束动态掩码。结合前面的移动试验中有效更新率、较低后处理开销及与 EMSANet 接近的 SUNRGB-D mIoU，ESANet 适宜作为默认移动语义重建模型。

**EMSANet** 在共享 RGB-D 特征基础上增加实例中心、像素偏移、朝向与场景任务，EMSANet 静态图中有两个关联实例编号。ACL 349.7 ms，与 ESANet 接近，而后处理 1147.9 ms，比 ESANet 多约 75%；模型 RSS 峰值 712.8 MiB，也是七轮最高。停车状态下可连续正常推理，移动状态中 CPU 竞争曾造成大量结果过期。需要独立识别同类家具、理解实例匹配或开展动态对象地图教学时，优先在停车观测点运行 EMSANet。

### 最终模型选型建议

| 教学目标 | 推荐模型 | 运行方式 |
| --- | --- | --- |
| 默认快速移动三维语义地图 | **ESANet** | 纯激光导航、640×480 RGB-D、2 cm TSDF、单模型低频感知 |
| 室内家具实例及动态物体变化 | **EMSANet** | 优先停车观察，演示独立实例与实际移物前后表面更新 |
| 快速三维点云语义分割 | **PointNet** | 比较低 ACL 时间及 CPU 点块采样成本 |
| 局部几何和精细点云分割 | **PointNet++** | 停车或离线关键帧，接受邻域准备耗时 |
| 低频移动人员候选 | **DROW3** | 单帧低频感知，并保留物理雷达碰撞保护 |
| 连续扫描人员检测 | **DR-SPAAM** | 约 1 Hz 的连续扫描，核对状态间隔与候选正确性 |
| 近距离透明物体补全 | **DFNet** | 专门的 0.3～1.0 m 场景，单独验证补全精度 |

可先在停车状态运行 ESANet，观察激光地图与三维语义地图，再切换 EMSANet 检查实例关系和静态动态物体移除。PointNet 与 PointNet++ 用于比较特征提取与前处理的实际成本，两个雷达模型及 DFNet 按各自任务独立开展。相机保持 640×480，课堂快速界面采用 2 cm TSDF，复现前述实测时使用 1 cm，并按需选择 RViz2 模型界面。后续融合导航组合的稳定性、优化版移动动态清理、长期地图一致性和七模型同时运行仍需要单独验证。七轮原始结果、完整网格、动态移除证据及测试方式详见[同场景七模型工程记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。

### 发布候选的实车回归与网格刷新开销

完成上述停车测量后，以优化代码重新进行 ESANet 的两米移动建图。新驱动通过板端 9 项测试及禁运动联调。首次启动在零速握手阶段退出，随后补充新零速消息确认。第一次实际移动因定位超过 2 s 未更新而停止，重新对齐原点后将几何请求由 3 Hz 降到 2 Hz、语义请求由 0.25 Hz 降到 0.125 Hz，并限制快速初始转向角。最终会话完成两个观测点并自动返航，退出码 0，独立雷达测得距当轮起点 8.95 cm、航向差 1.89°，距共同原点 9.75 cm、航向差 2.11°。

![ESANet 优化后实车自动返航网格](./img6/r550-review-esanet-rviz.png)

*图27　降低几何与语义请求频率后，ESANet 的实际移动三维地图。小车完成两个观测目标并回到起点附近，完整网格由 143852 个顶点和 237945 个三角面构成。*

本轮实际轨迹 5.36 m、最大径向距离 1.55 m，位姿记录时长约 170 s。板端发布 241 个几何帧，电脑融合 207 帧，实际融合率 1.304 Hz，平均单帧积分 8.70 ms。19 次 NPU 推理均有效发布，ACL 均值 1138.7 ms，语义更新率约 0.123 Hz。导航阶段三可用核 CPU 均值约 99.97%，最低可用 RAM 4794 MiB，电脑容器 CPU 均值约 176%，内存均值 664 MiB。地图清理后保留 237945 个三角面，末次过滤 4080 个顶点。移动场景存在物体变化时的清除准确率仍需专项验证。

当完整地图逐渐增大时，即使单帧 TSDF 积分快速，提取完整网格、动态表面过滤、语义投票映射、网格简化与 PLY 保存也会增加刷新耗时。这轮电脑最后一次网格处理用时 4.454 s，而 RViz2 只显示约 16000 个三角面。程序完成上一次网格处理后才等待下一次 6 s 刷新间隔，地图较大时两次显示更新可能相隔约 10 s。相机采集频率、TSDF 积分频率和三维显示刷新频率应分别测量。

为选择适合相机和教学的体素尺寸，返航后保持相机静止，采集 24 帧实际 640×480 RGB-D 数据。14939 个连续有效像素的深度时间标准差中位数为 1.66 mm，第 95 百分位为 4.43 mm。该测量反映当前场景深度重复性，绝对测距误差仍需外部参考。随后采用同一序列的最近八帧及一致性过滤，分别构建四种体素分辨率的网格。

| 体素边长 | 完整三角面 | 八帧积分耗时 ms | 提取与准备耗时 ms |
| --- | ---: | ---: | ---: |
| 1 cm | 2842 | 46.57 | 3.05 |
| 1.5 cm | 1029 | 35.22 | 1.38 |
| 2 cm | 470 | 36.17 | 1.17 |
| 3 cm | 162 | 30.50 | 0.34 |

2 cm 体素的三角面数量比 1 cm 减少 83.5%，3 cm 在这一有限视角下进一步减少至 162 面，细长部件可能难以表示。本案例将快速课堂界面 `--quick-2m` 默认调整为 2 cm，继续保留完整像素步长和 640×480 深度采集。如果需要重现本节 1 cm 实测，可设置 `CASE6_MESH_RESOLUTION=.01`。同输入的静止测量适合观察体素尺度与表面覆盖的关系。

2 cm 移动复测进一步验证了实际运行开销。ESANet 累计融合 267 帧，完整网格 46452 个三角面，实际融合 1.459 Hz，末次处理耗时 0.625 s；一个观测目标超时，自动返航偏移 12.60 cm。EMSANet 首轮触发位姿更新超时保护。将几何请求由 2 Hz 降至 1 Hz 后，EMSANet 完成两个观测点并自动返航，实际融合 0.785 Hz，完整网格 47145 个三角面，末次处理耗时 0.797 s，返航偏移 11.95 cm。DFNet 在相同 1 Hz 设置下完成两个观测点并返航，实际融合 0.869 Hz，完整网格 42584 个三角面，返航偏移 14.49 cm，超过本案例 12 cm 对照门限，程序暂停等待复位。由于采集频率、路径和有效深度各有差异，这些移动结果适合分析实时性和导航稳定性，不宜以三角面数直接排序几何精度。移动中的板端定位与导航资源竞争仍需监测。

### 七种模型的 2 cm 移动建图对照

DROW3 首轮定位超时停车，复位后进一步将几何请求频率降至 0.75 Hz。此配置完成了 DROW3、DR-SPAAM、PointNet 和 PointNet++ 的两个观测点以及自动返航。以下列出七种模型各自最后一次移动会话的实测数据。所有会话保持 640×480 相机输入、2 cm 体素、2 m 探索半径和 0.125 Hz 模型请求频率。

| 模型 | 几何请求/实际融合 Hz | 完整三角面 | ACL 均值 ms | 发布/请求 | 板端分配核 CPU % | 返航偏移 cm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 2/1.459 | 46452 | 1074.88 | 20/22 | 94.20 | 12.60 |
| EMSANet | 1/0.785 | 47145 | 1338.91 | 6/12 | 91.67 | 11.95 |
| DFNet | 1/0.869 | 42584 | 150.89 | 5/20 | 93.85 | 14.49 |
| DROW3 | 0.75/0.662 | 59832 | 379.12 | 11/11 | 94.80 | 9.91 |
| DR-SPAAM | 0.75/0.641 | 71297 | 843.64 | 24/24 | 95.27 | 11.99 |
| PointNet | 0.75/0.669 | 39723 | 53.63 | 17/17 | 92.90 | 7.61 |
| PointNet++ | 0.75/0.696 | 55234 | 283.86 | 3/12 | 92.52 | 6.14 |

返航偏移由独立雷达估计相对本轮起点的距离。DR-SPAAM 相对共同原点的累计偏移为 16.58 cm，因此虽完成返航仍需要人工复位。电脑 RViz2 和 Open3D 容器的 CPU 采样均值为 121.8%～144.0%（100% 对应一个逻辑核），内存均值为 397.9～442.6 MiB。与此前 1 cm ESANet 的容器资源测量相比，2 cm 对课堂移动显示更合适；实际运行频率也有变化，应结合前面的同输入体素试验理解精度与开销的关系。

![ESANet（2 cm）](./img6/r550-mobile-2cm-esanet.png)

![EMSANet（2 cm）](./img6/r550-mobile-2cm-emsanet.png)

![DFNet（2 cm）](./img6/r550-mobile-2cm-dfnet.png)

![DROW3 重试（2 cm）](./img6/r550-mobile-2cm-drow3-retry.png)

![DR-SPAAM（2 cm）](./img6/r550-mobile-2cm-dr-spaam.png)

PointNet 的移动网格见图16。

![PointNet++（2 cm）](./img6/r550-mobile-2cm-pointnet2.png)

早期移动测试可用于理解 ESANet 的 RGB-D 场景语义、EMSANet 的实例结构和 PointNet 的点云分割；近期联合链路失联后不能据此认定当前配置已稳定。PointNet++ 的局部邻域构建与采样在板端负载竞争时增加端到端延迟，本轮 12 次推理仅 3 次及时发布；DFNet 的输入距离限制导致 20 次请求中仅 5 次成功，适合近距离补全演示。DROW3 与 DR-SPAAM 可用于激光人员候选对照，其检测结果通过关联表面和候选环展示。教学移动模式必须关注有效模型发布、位置新鲜度和返航复核，保留前述静态同场景测量用于严格模型比较。

### 动态表面清除与多传感器融合导航

累计三维网格需要及时处理移动物体。实车停车验证中，放置物体产生了 353 个近场前景候选顶点，移走后累计网格仍有 128 个候选点残留。残留集中于低处的深度缺失区域。程序使用最近三帧中的两次有效自由空间证据、原始深度像素和有时限的人体语义关联。对距已确认清理表面 15 cm 内、位于相机前 1.5 m 且持续缺失深度的无占用证据碎片，进一步执行局部网格清理。已清理表面的类别与实例投票同步删除，实测占用可恢复对应表面。

保存的五帧真实移除后深度回放中，仅使用直接自由空间证据时剩余 193 个候选点，启用补充规则后剩余 0 个。七种模型配置共用的 Open3D 累计 TSDF 合成回放也分别将 315 个前景顶点清理至 0。该结果验证清理算法，最终版本的移动场景实时清理延迟仍需独立实测。

融合导航采用激光雷达与 RGB-D 实测障碍观测，沿用轮编码器与 IMU 的 EKF、激光 SLAM、Nav2 路径规划、碰撞监控和自动返航。电脑端运行 640×480、2 cm TSDF 三维重建。神经网络对满足近距离条件且年龄不超过 3 s 的人员观测提供额外限速输入。ESANet 与 EMSANet 使用有实测深度的人体语义点，DROW3 与 DR-SPAAM 使用激光人员候选，其他三种模型继续提供对应建图感知结果。

```mermaid
flowchart LR
    L[激光雷达] --> S[激光 SLAM]
    I[编码器与 IMU] --> E[EKF 位姿]
    S --> N[Nav2 规划和控制]
    E --> N
    L --> C[实测障碍层与碰撞监控]
    D[RGB-D 相机] --> C
    C --> N
    D --> M[NPU 模型]
    L --> M
    M --> A[新鲜人员观测限速]
    A --> N
    D --> T[电脑 Open3D TSDF]
    M --> T
    E --> T
    S --> T
    T --> R[RViz2 动态语义网格]
    N --> H[探索与返航]
```

停车充电期间，ESANet 和 DROW3 分别完成禁电融合连接验证。ESANet 首轮融合 130 帧，实际 0.925 Hz，板端分配核 CPU 均值 90.57%，模型发布平均年龄为 7.31 s，因此未触发 3 s 新鲜度门限内的限速。采用 0.75 Hz 几何与 0.125 Hz 模型请求的复验完整退出，实际融合 0.716 Hz，板端 CPU 均值 83.58%，模型平均发布年龄仍为 5.99 s。DROW3 融合 35 帧，实际 0.722 Hz，板端分配核 CPU 均值 81.62%，实际发布了 75% 限速并在结果过期后释放。三轮底盘串口均未发送非零速度命令。上述融合模式的运动、避障和返航尚无该配置下的通过证据。

### 七种模型统一融合静态验证

保持小车充电停车，完成剩余五种模型的真实融合静态导航检查。桌面仍采用 2 cm TSDF、640×480 RGB-D、0.75 Hz 几何请求；模型请求为 0.125 Hz。DFNet 首次八次请求都因实际深度超出 0.3～1.0 m 范围而拒绝，放置近距离物体后补测通过。PointNet、PointNet++ 与 DFNet 补测场景增加了近距离物体，DROW3 则沿用此前 0.25 Hz 模型请求实验，表中数据用于统一入口和实际运行能力验证。

| 模型 | ACL 均值 ms | 成功发布/请求 | 实际融合 Hz | 板端分配核 CPU % | 最低可用内存 MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| ESANet | 954.2 | 6/6 | 0.716 | 83.58 | 4785 |
| EMSANet | 1152.5 | 7/7 | 0.704 | 85.79 | 4697 |
| DFNet（近距离补测） | 149.8 | 8/8 | 0.692 | 84.40 | 5040 |
| DROW3 | 369.5 | 10/10 | 0.722 | 81.62 | 5031 |
| DR-SPAAM | 900.6 | 7/7 | 0.694 | 84.95 | 4941 |
| PointNet | 61.7 | 8/8 | 0.726 | 84.13 | 5045 |
| PointNet++ | 290.5 | 2/5 | 0.718 | 84.38 | 4956 |

五种补测的桌面容器平均内存为 371.2～420.6 MiB。EMSANet 的实例后处理与模型渲染开销较大；PointNet 的 ACL 推理耗时最低，但其几何前处理仍需要 CPU 时间；PointNet++ 的邻域计算使三次输出超过显示期限。DR-SPAAM 本轮平均发布年龄 4.41 s，人员候选用于显示，附加导航限速未触发。DFNet 的补全结果保持独立，激光雷达与实测深度负责障碍观测。

![ESANet 融合静态建图](./img6/r550-fusion-static-esanet.png)

![EMSANet 融合静态建图](./img6/r550-fusion-static-emsanet.png)

![DFNet 近距离融合静态建图](./img6/r550-fusion-static-dfnet-near.png)

![DROW3 融合静态建图](./img6/r550-fusion-static-drow3.png)

![DR-SPAAM 融合静态建图](./img6/r550-fusion-static-dr-spaam.png)

![PointNet 融合静态建图](./img6/r550-fusion-static-pointnet.png)

![PointNet++ 融合静态建图](./img6/r550-fusion-static-pointnet2.png)

使用同一个桌面 `MeshFusion` 节点依次切换七种模型，对此前实物移除后保存的五帧真实深度进行回放。每种配置重新初始化地图状态，原物体在场网格的 353 个前景候选点均清除至 0。合成累计 TSDF 回放中，每种配置也将 315 个前景顶点清除至 0。公共动态清除算法和统一模型切换通过验证；真实连续移动时的残影清除速度、定位稳定性及自动返航仍需实车确认。所有静态会话均未向底盘发送非零运动命令。

### 后续板端 5 cm 融合导航复验

在电脑 Open3D 方案之后，还单独测试了 320×240、5 cm 板端 OctoMap 与融合导航。ESANet 移动轮完成两目标、返航并保存地图，但 OctoMap 在清理阶段异常退出，会话退出码为 1；这是地图与运动完成、完整程序收尾失败的混合结果。EMSANet 后续静态复验正常退出，但移动轮返航阶段再次失联，最终停车和地图保存未确认。DROW3 与 DR-SPAAM 各自的后续移动轮完成两目标与返航，退出码为 0。

后续 PointNet 和 PointNet++ 轮次也分别完成两目标、返航并正常退出；相对各自起点的独立雷达位移分别为 3.08 cm 和 0.88 cm。但相对共同原点的航向偏差分别为 $-11.39^\circ$ 和 10.15°，均超过 8° 比较门限，因此程序暂停后续对照并要求复位。这些偏差不是点云模型分类精度。各轮条件、输出与故障记录见[导航集成实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。这些结果属于板端 5 cm 融合导航，不能替代前面的 1 cm Open3D 建图结果，也不能据个别成功轮次认定所有模型和完整链路已通过长期稳定性验收。

### 板端模型最终实测与故障排查

板端演示统一采用 320×240 RGB-D、5 cm OctoMap、0.5 Hz 几何更新、0.125 Hz 模型请求与 2 m 快速路线。几何障碍观测仍来自激光雷达和实测深度。神经网络提供类别、实例、深度补全或人员候选，点云几何与语义信息按各模型的任务契约结合。

EMSANet 并发融合导航时曾发生整板重启。独立实景输出检查共 31 帧，五个输出张量形状、有限数值、类别索引和实例几何均符合检查条件，推理进程 RSS 从约 677 MiB 升至约 683 MiB 后趋于稳定。完整融合导航禁用神经网络的实车对照顺利完成两处观测及自动返航，独立雷达测得返航偏移 2.02 cm。为降低并发负载，程序复用 EMSANet 的主机输出缓冲区，将移动模式 RGB、深度历史限制为 6 帧、12 帧，单模型结果队列容量为 1。推理忙时跳过新请求，共享导航 CPU 达到 80% 暂停发起推理，降至 70% 以下恢复。导航运行期间 CPU 和内存由已有资源采样器统一记录，移除周期性 NPU 管理命令调用。

保持相同软件和导航参数，使用安克充电宝独立为香橙派供电。用户将原绿联 PD60 供电线更换为绿联 PD100 供电线后，完成实车任务；换回原 PD60 线后在返航起始阶段再次失联；重新使用 PD100 后完成地图保存和正常退出。这三轮对照表明原供电线或供电链路与故障具有明显相关性，具体瞬时电压、电流和 PD 协商情况尚未测量。PD100 首次返航位置误差 3.53 cm、航向差 −6.43°；第二次返航位置误差 5.92 cm、航向差 24.82°，后者超出 8° 对照门限。日志显示 SLAM 在第二次返航过程中产生约 −21.6° 的地图与里程计航向修正，因此将实体车头对齐改为使用轮速与 IMU 融合的连续里程计坐标系初始航向，并以独立雷达进行最终复核。修正后使用 PD100 完成两目标、返航和地图保存，独立雷达测得本轮返航偏移 8.03 cm、航向差 −4.87°，相对共同原点偏移 6.76 cm、航向差 −2.65°，均通过门限。板卡重启时，开机停车服务发送零速度并核对串口反馈，实车过程仍需现场独立急停。

| 模型 | 有效发布帧 | 三核 CPU 均值 | OctoMap 节点 | 相对本轮起点返航位移 | 实测状态 |
| --- | ---: | ---: | ---: | ---: | --- |
| ESANet | 16 | 84.50% | 23213 | 地图残差 3.8 cm | 两目标及地图保存完成，早期退出异常 |
| EMSANet（PD100 航向修正后） | 11 | 66.07% | 26656 | 独立雷达 8.03 cm | 完整通过 |
| DFNet | 7 | 83.20% | 25855 | 独立雷达 6.32 cm | 完整通过 |
| FDCT | 2 | 74.31% | 25411 | 独立雷达 4.71 cm | 完整通过 |
| DROW3 | 23 | 80.94% | 22514 | 独立雷达 5.56 cm | 完整通过 |
| DR-SPAAM | 18 | 85.00% | 27459 | 独立雷达 4.99 cm | 完整通过 |
| PointNet | 14 | 82.75% | 25497 | 独立雷达 3.08 cm | 任务完成，共同原点航向超限 |
| PointNet++ | 20 | 82.24% | 19910 | 独立雷达 0.88 cm | 任务完成，共同原点航向超限 |

以上数值来自各模型的实际移动会话，EMSANet 和 FDCT 采用后续负载优化与 PD100 供电线，其他六种模型采用各自已记录的板端版本。自动选点与路径存在差异，CPU、地图节点和发布帧数用于说明教学运行开销及结果规模，几何或识别精度应结合前文统一静态场景和公开数据集的测量进行评价。ESANet 适合类别语义演示，EMSANet 可进一步展示实例。DFNet 和 FDCT 适用于近距离深度补全，DROW3 与 DR-SPAAM 提供雷达人员候选，PointNet 与 PointNet++ 用于点云分割及邻域计算成本比较。

使用另一台充电宝及同一 PD100 供电线再次运行 EMSANet，板卡全程稳定，完成建图、正常退出并保存 25749 个 OctoMap 节点和 7803 个语义体素。相对起点的独立雷达返航位移 7.18 cm、航向差 6.84°。共同原点累计位置偏移 14.18 cm 超出 12 cm 门限，批次自动暂停。充电宝品牌型号待补充。

### 八种模型同场景透明可乐瓶建图对照

在小车停车状态，将透明可乐瓶与不透明瓶固定摆放在 Astra S 前。相机采用 320×240，电脑 TSDF 为 2 cm、1 Hz。深度补全模型各测量 90 s，其余六种模型各测量 45 s；RGB-D 与点云模型请求 0.25 Hz，雷达模型请求 1 Hz。每轮重新初始化显示地图。原始 RGB 在八轮结束后、移开瓶子前直接采集。

![Astra S 原始 RGB 场景](../../samples/case6/docs/images/r550-static-bottle-rgb.png)

![DFNet 透明瓶静态建图](../../samples/case6/docs/images/r550-static-bottle-dfnet.png)

![FDCT 透明瓶静态深度补全](../../samples/case6/docs/images/r550-static-bottle-fdct.png)

![ESANet 同场景类别语义三维图](../../samples/case6/docs/images/r550-static-bottle-esanet.png)

![EMSANet 同场景实例语义三维图](../../samples/case6/docs/images/r550-static-bottle-emsanet.png)

![DROW3 同场景人员候选三维图](../../samples/case6/docs/images/r550-static-bottle-drow3.png)

![DR-SPAAM 同场景人员候选三维图](../../samples/case6/docs/images/r550-static-bottle-dr-spaam.png)

![PointNet 同场景点云语义三维图](../../samples/case6/docs/images/r550-static-bottle-pointnet.png)

![PointNet++ 同场景点云语义三维图](../../samples/case6/docs/images/r550-static-bottle-pointnet2.png)

| 模型 | 有效发布 | 前处理 ms | ACL ms | 后处理 ms | 板端全核 CPU 均值 | 最低可用内存 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DFNet | 22/22 | 9.61 | 116.91 | 27.69 | 17.82% | 5511 |
| FDCT | 22/22 | 5.26 | 87.30 | 31.26 | 16.75% | 5511 |
| ESANet | 11/11 | 60.21 | 246.01 | 274.03 | 21.54% | 5248 |
| EMSANet | 11/11 | 58.60 | 267.30 | 172.14 | 21.65% | 5186 |
| DROW3 | 43/43 | 45.47 | 360.10 | 17.17 | 24.62% | 5501 |
| DR-SPAAM | 43/43 | 48.07 | 458.12 | 16.77 | 25.16% | 5412 |
| PointNet | 11/11 | 31.33 | 42.32 | 4.85 | 20.20% | 5517 |
| PointNet++ | 11/11 | 466.24 | 148.90 | 4.83 | 24.10% | 5450 |

透明杯首次对照中，DFNet 与 FDCT 均发布 22 帧，平均推理 117.38 ms、87.29 ms，FDCT 每帧平均预测 53629 个缺失像素。可乐瓶复测中 DFNet 的预测像素仍为零，FDCT 每帧平均预测 53790 个缺失像素，RViz2 以黄色单独展示最多 4096 个预测点。两轮均可见真实测量的透明物体局部缺失。FDCT 较宽输入范围和不同网络输出也会补全大面积未知背景，实际补全准确性需依据独立真值验证。雷达人员候选及点云分类结果反映不同任务的预测能力，八种模型共享同一真实深度建图链路。

本轮同场景数据进一步支持以下选型。

| 教学任务 | 首选与对照 | 实测差异及原因 |
| --- | --- | --- |
| RGB-D 类别语义 | ESANet；EMSANet 用于实例扩展 | 两者 ACL 分别为 246.01、267.30 ms，EMSANet 多出实例中心及偏移分支，可显示独立实例；本轮 ESANet 后处理耗时更高，后处理实现和场景输出也会影响端到端延迟。 |
| 近距离透明物体 | FDCT；DFNet 用于精度对照 | FDCT ACL 耗时低约 25%，采用 OSA 特征聚合与像素重排解码；较宽的有效深度范围有利于本场景补全。DFNet 在共同 TransCG 数据协议下误差更低，实际瓶体精度仍需真值。 |
| 雷达人员候选 | DROW3；DR-SPAAM 用于时序实验 | ACL 分别为 360.10、458.12 ms，DR-SPAAM 增加空间注意力和时序关联，适合连续扫描；固定静态场景中的人员候选需结合真实标注确认。 |
| 三维点级语义 | PointNet；PointNet++ 用于局部几何实验 | PointNet 直接处理点集合，ACL 42.32 ms；PointNet++ 层次采样和邻域分组增加 CPU 前处理至 466.24 ms，适合低频关键帧对照。 |

八种模型均完成静态发布，各 RGB-D 与点云模型实测更新约 0.247 Hz，两种雷达模型约 0.93–0.94 Hz。动态清理沿用公共实测深度路径，前文的实物清除及七配置回放证据仍适用其已测范围；FDCT 新增的深度预测层有独立替换机制，尚未进行专门的实物移除计时。用于入门教程的默认路线建议采用 320×240 实测深度、5 cm OctoMap 与按需启用单模型，优先保证导航、避障和返航的更新时序。

### FDCT 板端移动三维建图与自动返航

移除前方瓶子后，使用 320×240 RGB-D、5 cm OctoMap、0.5 Hz 几何更新、0.125 Hz 模型请求与 2 m 快速路线运行 FDCT。两处观测点全部到达，自动返航，独立雷达测得相对起点偏移 4.71 cm、航向差 −2.99°，相对共同原点偏移 3.26 cm、航向差 3.09°，均满足门限。主控全程在线，程序正常退出，保存 25411 个 OctoMap 节点和 2143 个辅助语义/深度体素。

导航阶段 CPU 均值 74.31%、峰值 96.66%，最低可用内存 5330.66 MiB；52 次请求因负载跳帧，3 次实际尝试中 2 次有效发布、1 次因缺少 0.3～1.5 m 有效测量而拒绝，ACL 平均耗时 92.65 ms，前处理和后处理均值为 30.26 ms、70.00 ms。移动期间分段开启电脑 RViz2 转发，实际模型更新频率随负载下降。1022 帧新鲜深度均有有效数据，末次底盘反馈零速。FDCT 的预测补全用于辅助三维显示，激光雷达与实测深度负责导航障碍观测。

![FDCT 移动建图与实时 RGB](../../samples/case6/docs/images/r550-board-semantic-5cm-fdct.png)

## 实验总结与迁移练习 {#src-experiment-case6-h34}

完成本案例后，按阶段提交实验记录。

1. ROS 2 通信。列出节点与话题，说明激光扫描、里程计、地图和 TF 的关系，在 RViz2 中检查数据与坐标一致性。
2. 几何建图。比较 5 cm 与 2.5 cm 占据体素的地图细节、点云频率和计算负荷，再观察 1 cm TSDF 的连续表面，解释未知区域、真实物体尺寸与定位误差的关系。
3. 自主导航。在教师监护下记录一轮探索与返航的任务状态，说明地图坐标残差与独立定位误差的区别。
4. NPU 语义感知。结合公开数据集对照图和实车静态图，选择一个 RGB-D 分割模型和一个人员检测模型，解释网络结构、精度、三维效果、端到端延迟与资源的取舍。使用同一传感器点块比较 PointNet 和 PointNet++ 的前处理比例，观察类别、实例及人员候选，记录错误类别、遮挡及实际更新频率。对比 ESANet 和 EMSANet 的几何刷新与语义刷新频率，解释过期丢弃对有效发布率的影响。
5. 动态建图。停车时完成物体放置前、在场和移除后的三次地图保存，统计 3 cm 近邻范围内的残留顶点和原背景保留比例，解释无有效深度、遮挡以及语义误判对清除结果的影响。

可用 ChatGPT 或 DSH 辅助阅读对应模块和解释日志。例如，请工具在案例目录内梳理深度图、`CameraInfo`、点云与地图的处理链，列出实际运行的话题及验证命令，再根据自己的实验输出判断哪个环节出现瓶颈。所有结论应以本次采集的实测记录为依据。
