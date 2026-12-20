# 案例 6：智能小车

## ROS 2 智能小车系统 {#src-experiment-case6-h1}

本案例在昇腾 310B 上构建一台室内移动机器人。小车首先要知道自己在哪里、周围哪些区域可以通行，随后才能选择目标、规划路线并控制底盘。R550 差速底盘提供运动执行与轮式里程计，M10P 激光雷达和 Astra S RGB-D 相机提供环境观测。ROS 2 Humble 将各功能连接为完整系统，SLAM Toolbox 或 RTAB-Map 建立地图与估计位姿，Nav2 配合探索程序完成导航。电脑上的 RViz2 显示实时地图、机器人位姿、点云、局部障碍和语义标记。昇腾 NPU 则进一步识别地图中的物体和人员。

完成本案例后，学生应能够：

- 理解 ROS 2 节点、话题、服务、动作及 TF 坐标系在导航系统中的用途。
- 观察二维栅格地图与三维点云，比较不同传感器及 SLAM 框架的建图效果。
- 在监督条件下完成自主探索与返航，利用 RViz2 和 ROS 2 命令分析运行状态。
- 按需启用昇腾 NPU 感知模型，为几何地图补充物体类别、实例和人员位置，并观察静止条件下的人员运动轨迹。

### ROS 2、SLAM、Nav2 和 RViz2 的关系 {#case6-ros2-architecture}

ROS 2 是机器人软件的通信与运行框架，运行在 Ubuntu 22.04 上。节点通过话题、服务和动作交换消息，分布式通信采用 DDS（数据分发服务）。各功能共同组成从传感器到运动执行的闭环。

![ROS 2 智能小车整车架构、CPU 导航与 NPU 语义感知支路](img6/board-mapping-flow.png){#fig:case6-board-mapping-flow .case6-textbook-figure width=131.4mm}

*图1　智能小车的板端建图控制、NPU 感知与电脑 RViz2 显示架构。*

- **SLAM（同步定位与建图）**根据传感器观测和运动估计更新地图，同时计算机器人在地图中的位置。
- **Nav2（导航框架）**读取地图、TF 和实时障碍观测，使用规划器、控制器及碰撞监控完成目标导航。
- **explore_lite（自主探索）**从地图的已知与未知区域边界选择目标，通过 Nav2 的 `NavigateToPose` 动作提交目标。案例程序还管理任务结束和返航。
- **RViz2（机器人三维可视化工具）**订阅地图、TF、机器人模型和传感器数据。当前电脑端查看器通过 SSH 单向转发显示指定话题，运动控制在开发板独立执行。
- **昇腾 NPU**在启用语义模型时执行 OM 神经网络推理，CPU 负责数据准备、几何处理、后处理和 ROS 2 消息发布。语义结果通过独立话题叠加显示，当前 Nav2 的代价地图仍使用几何地图、激光和深度障碍数据。

### 从程序入口认识节点 {#case6-ros2-entry}

`native_room.py` 是本案例的实际启动入口。它根据传感器和定位选项启动驱动、EKF、地图节点及 Nav2 各服务器，检查节点通信和速度链，随后启动探索器。启用语义模型时，在建图节点就绪后启动 PyACL 工作进程和 ROS 2 桥接节点，再进入导航任务。

- `ros2/src/ascend_r550_driver/`：R550 串口驱动、里程计与底盘运动。
- `ros2/src/ascend_r550_navigation/native_room.py`：选择传感器、启动定位与建图、管理 Nav2 自主探索和返航。
- `ros2/src/ascend_r550_navigation/config/`：ROS 2 通信、SLAM、定位与导航参数。
- `vision/semantic_static_worker.py`：读取感知输入，通过 PyACL 执行指定 OM 模型。
- `ros2/src/ascend_r550_navigation/semantic_static_bridge.py`：订阅图像或雷达消息，将推理结果转换到地图坐标并发布。
- `ros2/rviz/run_live.sh` 与 `map_relay.py`：启动电脑端 Docker RViz2，并单向转发板端显示所需话题。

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

*图2　纯激光雷达房间占用栅格地图。白色为空闲，黑色为占用，灰色为未知区域；已知格占 39.12%。*

该地图分辨率约 4 cm，已知格占 39.12%。五个目标成功说明实验达到设定任务数量，判断全房间覆盖还需要观察未知区域。

### 定位、路径规划与控制 {#case6-lidar-map-stack}

SLAM Toolbox 在线更新二维地图 `/map`，EKF 提供连续运动估计。Nav2 全局代价地图结合占用栅格、实时障碍及膨胀区域确定通行代价，局部代价地图随机器人移动更新附近障碍。探索器 `explore_lite` 从已知空闲区与未知区的边界选择目标，向 `bt_navigator` 提交 `/navigate_to_pose` 动作。行为树组织 `planner_server` 计算路径、`controller_server` 跟随路径以及必要的恢复动作。

控制器把速度发布到 `/room/nav_vel`，`velocity_smoother` 平滑速度后发布到 `/room/smoothed`，`collision_monitor` 检查扫描和深度障碍并输出 `/room/safe_cmd_vel`，最后由 `ascend_r550_driver` 驱动底盘。底盘反馈再次进入 EKF，形成连续控制闭环。融合模式还会使用 `/room/fused_map` 和 `/room/depth_navigation`，因此深度相机的几何观测可以直接参与避障。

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

相机驱动调试曾比较过两种远程显示方式。SSH 转发需要额外序列化及重新发布消息，独立的 `astra_preview` 实验采用 ROS 2 DDS 单播，让 Docker 中的 RViz2 直接订阅开发板上的话题。图3和表3记录这一相机预览实验。

![Astra S 深度相机到 RViz2 的 DDS 数据链路](img6/rgbd-dds-flow.png){#fig:case6-rgbd-dds-flow .case6-compact-figure width=74.0mm}

*图3　独立相机预览实验中，Astra S 数据经 DDS 单播传输至 RViz2。*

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

本次板端至电脑的 TCP 实测接收吞吐为 44.84 Mbit/s，说明网络适合传输必要的预览数据，完整的感知计算宜在板端完成。JPEG 编码、DDS 载荷、网络及全部测量参数见[相机传输实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/05-r550-astra-s-rgbd-camera.md)。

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

实际有效点数还取决于深度有效范围及反射情况。导航选择 80×60 点云，较少的点能减少板端投影、碰撞检查和地图更新的工作量。当前程序将导航点云限频至 5 Hz，按表5的消息布局计算，80×60 点云载荷为 3.072 Mbit/s；完整 320×240 点云则达到 49.152 Mbit/s。这些是理论载荷，实际网络转发频率和消息开销还需要测量。

OctoMap 进一步将点云融合为三维占用空间。本节从已经验证的 5 cm 三维体素分辨率出发，再进行 2.5 cm 对照，每轮都只运行一套板端三维地图。5 cm 指最小体素边长，因此墙、桌椅边缘和细小结构在显示时会呈现方块状。点云降采样也可能减少细小物体的可见点。这两项是本案例三维地图细节的明确影响因素，相机测距精度、标定及 TF 误差仍需要用实物分别验证。

二维 SLAM 另有 4 cm 的平面占用栅格，供全局导航使用。每轮实验只使用一种 OctoMap 体素分辨率，以便比较三维地图细节和资源开销。

### 昇腾 310B 的板端几何建图 {#case6-board-only-mapping}

结合图1，当前 `native_room.py` 将相机、SLAM、OctoMap 和 Nav2 都启动在开发板上。以下是 320×240 融合建图配置的处理过程。

- **接收深度图和相机内参**在 310B 端完成，320×240@30 Hz（采集配置）。
- **计算导航点云**在 310B CPU 上完成，80×60，当前导航支路将 `/camera/preview/depth/points` 限频到 5 Hz 后发布 `/room/depth_navigation`。下表的历史测量使用先前 8 Hz 配置。
- **定位及二维建图**在 310B 端完成，SLAM Toolbox，4 cm 栅格。
- **三维体素建图**在 310B CPU 上完成，`--octomap-resolution` 选择 5 cm 或 2.5 cm 的单套 OctoMap。融合深度记忆模式的 `/room/octomap_points` 配置为 0.5 Hz。
- **路径规划、避障与控制**在 310B 端完成，Nav2、explore_lite 与底盘驱动。
- **可视化**在电脑端完成，接收并显示板端已经生成的地图、点云、扫描及 TF。

三维占用图的二维投影与 SLAM 原始地图合并为 `/room/fused_map`，供全局规划器和探索器使用。原始激光和深度点云继续参与实时障碍更新，局部移动窗口中的体素层用于保留近处三维障碍观测。实际导航时电脑通过 `map_relay.py` 单向接收板端话题，优先显示融合地图，并使用低频 OctoMap 输入点云作为远程点云预览。板端 ROS 域为 90，电脑 Docker ROS 域为 91，容器通过本地 ROS 2 消息显示地图与机器人模型。几何建图、控制和避障均在 CPU 上运行，使用 NPU 神经网络属于可选语义扩展。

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

*图4　RViz2 显示的二维融合地图、2.5 cm 三维占用体素与实车轨迹。*

蓝色体素表示深度相机观测到的三维障碍，平面栅格用于导航，橙线和粉线分别为探索和返航轨迹。分辨率选择应兼顾所需细节与计算负载，完整试验条件和资源数据见[三维建图工程记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/14-r550-hybrid-3d-mapping-optimization.md)。

## 自主探索、返航与建图框架选择 {#case6-lidar-rgbd-comparison}

纯激光雷达与雷达、深度相机融合均能完成室内五目标探索。下面的实车轨迹采用同一种经过点返航方法。融合模式能记录更多低矮障碍和三维占用空间，但前置相机仍有侧后方盲区，且增加了点云、建图及传输负载。

![两种模式使用相同返航方法的二维地图与实际运动轨迹](img6/r550-navigation-trajectory-comparison.png){#fig:case6-navigation-map-comparison .case6-textbook-figure}

*图5　纯激光雷达与雷达、深度相机融合模式的探索及返航轨迹。蓝线为探索，紫线为返航，绿色星标为起点，红色菱形为最终位置。*

路径长短、恢复次数和地图覆盖都会影响任务耗时。不同轮次的实测结果可验证系统功能，比较算法性能还需同路线、同起点和多轮复测。历史完整结果见[纯雷达与融合导航对照](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/16-r550-lidar-rgbd-comparison.md)。

### 自主探索、返航与故障恢复 {#smart-car-mission-flow}

小车完成串口、IMU、传感器自检后建立初始地图，探索器选择可达前沿目标，Nav2 完成规划、控制和碰撞预测。达到设定目标数、没有可达前沿或长时间无进展后，停止探索并返航。程序优先直接规划到原点，受阻时根据本次轨迹选择历史经过点重新规划。

![智能小车自主探索与自动返航程序流程](img6/smart-car-navigation-flow.png){#fig:smart-car-navigation-flow .case6-compact-figure width=112.2mm}

*图6　智能小车自主探索、自动返航及地图保存流程。*

返航位置动作成功表示到达地图中的目标位置。车辆的真实终点偏差还应通过独立定位或停靠传感器验证。故障恢复流程与正常任务流程共用停车、重新规划和停驱保护。

![智能小车驱动保护、任务暂停及自主故障恢复](img6/smart-car-fault-recovery-flow.png){#fig:smart-car-fault-recovery-flow .case6-textbook-figure width=141.1mm}

*图7　智能小车驱动保护、任务暂停与故障恢复流程。*

正常控制的速度平滑上限为前进 0.07 m/s，底盘还独立检查速度、传感器时效和控制源。短时故障须在取消旧动作、确认静止并恢复传感器后重新使能，持续故障则保持停驱。完整保护门限和实车修复回归见[导航恢复记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/18-smart-car-recovery-regression.md)。

### 纯深度相机导航 {#smart-car-depth-navigation}

Astra S 的深度视场约 58.4°，远小于周向激光扫描，车身转向时未观测的侧后区域仍是未知。用真实深度点云生成前向虚拟扫描，可以为局部避障提供距离观测，但窄视场和缺少重叠特征限制了纯视觉虚拟扫描的二维 SLAM。此前三轮该配置均未完成首个探索目标。

一种轻量基线使用轮式里程计与 IMU 的 EKF 位姿累积深度点云，生成 OctoMap 和二维投影。它已完成短距离探索和返航，长期运动中的里程计漂移需要额外定位约束。

### RGB-D SLAM 与位姿图优化 {#smart-car-rgbd-slam}

RTAB-Map 利用 RGB 图像特征和对齐深度建立视觉空间约束，通过位姿图优化修正运动估计，并在匹配条件满足时加入回环约束。本案例以 EKF 为运动先验，使用 RTAB-Map 优化后的 `map → odom_combined` TF 和二维地图进行规划，并通过 OctoMap 深度投影补充未观测的三维空间。

![RGB-D 图优化定位、地图和导航数据流](img6/smart-car-rgbd-slam-flow.png){#fig:smart-car-rgbd-slam .case6-textbook-figure width=111.5mm}

*图8　RGB-D 图优化定位、融合地图与导航数据流。*

局部避障使用实时深度障碍观测，未知距离保持无效值。RTAB-Map 也支持激光 ICP 配准，在融合模式下还可利用 RGB 外观提出回环候选。使用静止状态下的独立激光扫描作为物理位置和航向参考时，纯 RGB-D 导航过程仍由相机、里程计和 IMU 完成。

### 三种传感器与两种 SLAM 框架的实测比较 {#smart-car-three-sensor-regression}

下表选取各模式已有的代表性实车结果。融合模式的 SLAM Toolbox 使用独立深度障碍层和 OctoMap，RTAB-Map 使用激光 ICP 与 RGB-D。纯深度 SLAM Toolbox 对应历史虚拟扫描配置，当前 `wheel-imu` 纯深度入口实际使用 EKF 与 OctoMap。

**表7　五目标自主探索和独立返航误差对比**

| 模式及框架 | 探索目标 | 直接返航 | 独立位置（m） | 航向（°） |
| --- | ---: | --- | ---: | ---: |
| 纯雷达 SLAM Toolbox | 5/5 | 成功 | — | — |
| 纯雷达 RTAB-Map | 5/5 | 成功 | 0.101 | 1.69 |
| 融合 SLAM Toolbox | 5/5 | 成功 | — | — |
| 融合 RTAB-Map | 5/5 | 成功 | 0.142 | 14.89 |
| 纯深度 SLAM Toolbox | 0/5 | 未开始 | — | — |
| 纯深度 RTAB-Map | 5/5 | 成功 | 0.209 | $-0.07$ |

— 表示未获得对应的独立测量结果。物理验收阈值为位置偏差不超过 0.25 m、航向误差绝对值不超过 0.15 rad（约 8.59°）。本次融合 RTAB-Map 位置动作成功，独立航向仍待改善；纯雷达与优化后的纯 RGB-D RTAB-Map 两项通过。各轮路线、起点及恢复配置存在差异。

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

两轮分别采用 `--octomap-resolution 0.05` 和 `--octomap-resolution 0.025`，每轮结束后再启动下一轮。保持场景和其他参数不变。记录点云速率、地图细节及计算负荷。旧版 8 Hz 配置的历史实测可作为参考，当前代码的 5 Hz 限频应通过本次话题测量确认。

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

NPU 模型的推理延迟、CPU 前后处理时间和传感器至显示的总延迟属于不同指标。当前导航入口每次只启动一种模型，RGB-D 模型默认 0.5 Hz，雷达模型默认 1 Hz，可通过 `--semantic-hz` 调整至不超过 5 Hz。桥接节点限制每种输入最多一个在途推理请求，超出处理能力时降低有效更新频率。模型输出用于可视化和对照实验，现行碰撞监控和 Nav2 代价地图仍根据原始激光扫描与深度几何观测运行。

### 多传感器模型怎样产生语义信息 {#case6-npu-model-principles}

**RGB-D 语义与深度感知**

ESANet 采用 RGB-D 双编码器和多尺度特征融合，输出每个像素的物体类别，可结合深度投影到三维地图。SUNRGB-D 的 37 类模型使用 640×480 固定输入。EMSANet 采用 RGB-D 编码器和多任务解码器，在语义分割之外还输出实例中心、偏移、朝向及场景信息，使地图能够区分同类的不同实物。两者的全分辨率输入相同。

DFNet 接收 320×240 的 RGB 图像与深度图，利用深度补全网络恢复缺失深度，可用于观察近距离透明物体并生成辅助点云。

**二维激光雷达人员检测**

DROW3 使用二维激光扫描的局部距离窗口进行一维分类与回归，预测单帧人员候选的目标中心和置信度。DR-SPAAM 在局部窗口的基础上引入上一帧的记忆特征，输出连续人员候选以及供下一帧使用的时序状态，为外部跟踪器提供位置观测。

**三维点云语义分割**

PointNet 接收 4096 个点的 XYZ、RGB 及归一化位置特征，使用共享逐点网络与对称最大池化，输出 13 类室内点级语义。PointNet++ 进一步使用分层局部邻域采样、集合抽象和特征传播，将点云及 CPU 生成的几何张量作为输入，利用局部空间关系提高语义分割精度。

EMSANet 将同步 RGB-D 图像中的像素标记为类别或物体实例，再使用前面学习的深度反投影公式把像素转成三维点，并利用 TF 变换到地图坐标。实例可以显示类别、位置和空间范围。DR-SPAAM 使用时序特征提供人员检测候选。在独立静止感知实验中，雷达位置固定，CPU 跟踪器可关联短期轨迹 ID、速度和路径。移动实验使用采集时刻的 TF 将语义点投影到 `map`，通过 5 cm 体素内的类别投票累计三维语义地图。人员检测模型发布当前帧的人员候选位置，全局连续人员轨迹仍需验证移动坐标关联。

### 模型转换与单次推理性能 {#case6-npu-conversion-and-profiling}

8T（Ascend310B4）和 20T（Ascend310B1）使用 CANN 8.0.0 将同一 ONNX 分别转换为目标 SoC 对应的 OM。与当前室内多传感器感知有关的 21 份 OM（8T 10 份、20T 11 份）通过推理与 msProf 采集。PointNet++ 的几何采样计算在 CPU 预处理阶段完成，采用 GatherElements 的网络在两档 NPU 上均完成转换。

固定输入测试分别计量含主机输入输出拷贝的延迟、预载输入后的模型执行与同步延迟，以及 msProf 设备侧稳态迭代时间。三种统计均未包含传感器采集、语义后处理及显示。

<!-- pdf-figure-here -->

![8T 与 20T 的 OM 文件大小及固定输入含拷贝推理延迟](./img6/npu-conversion-fixed.png){.case6-benchmark-chart width=143mm}

*图9　OM 转换产物大小及固定输入含拷贝平均推理延迟。大小与延迟的色条量程分别为 150 MB 和 450 ms。*

<!-- pdf-figure-here -->

![8T 与 20T 预载输入执行和 msProf 整网迭代延迟](./img6/npu-resident-msprof.png){.case6-benchmark-chart width=143mm}

*图10　预载输入执行及同步耗时与 msProf 稳态迭代延迟对比。色条量程为 450 ms。*

图中 — 表示对应档位没有该产物，数值按显示精度舍入。原始数据、预热次数、测量轮数、转换失败路径和模型校验值均收录于[模型实测与选型记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)。

### 同一公开数据集的任务质量与速度 {#case6-npu-dataset-comparison}

语义分割使用类别平均交并比（mIoU），全景分割使用全景质量（PQ），雷达人员检测使用距离容差下的平均精度（AP），深度补全使用平均绝对误差（MAE）和均方根误差（RMSE）。这些指标必须在对应任务和相同数据集内比较。GPU 参考机的 RTX 5090D 使用 ONNX Runtime CUDA 执行同样本对照。评价使用 NYUv2 654 张、SUNRGB-D 5050 张、TransCG 23524 张、ClearGrasp real-test 113 张、JRDB 6920 帧及 S3DIS Area 5 的 68 个房间。ClearGrasp 使用最近邻预填充协议。

<!-- pdf-figure-here -->

![8T、20T 和 5090D 在 RGB-D 分割、深度补全、人员检测及点云分割上的精度](./img6/npu-dataset-accuracy.png){.case6-benchmark-chart width=143mm}

*图11　各感知任务的公开数据集精度与深度补全误差对比。色条长度按各组标示的量程绘制，精度越高越好，深度误差越低越好。*

各模型的推理延迟为逐样本含主机输入输出的平均值，CPU 前后处理另计。RGB-D 分割模型除 320×160 的 ESANet 外均采用 640×480 输入。

<!-- pdf-figure-here -->

![8T、20T 和 5090D 全量数据集推理延迟](./img6/npu-dataset-latency.png){.case6-benchmark-chart width=143mm}

*图12　公开数据集全量评价的逐样本平均推理延迟。色条量程为 450 ms。*

跨硬件的同数据集结果总体接近，但精度和速度的取舍因模型而异。例如，ESANet 在 NYUv2 上缩小输入后，8T mIoU 从 50.31% 降至 20.90%，说明单纯追求低延迟会明显降低识别质量。PointNet++ 的点云分割质量比 PointNet 更高，同时需要更长的推理时间与 CPU 几何预处理。

数据协议和模型输出也会影响评价。DFNet 在 ClearGrasp 采用最近邻预填充后获得图中的误差；EMSANet NYUv2 的实例中心与软件参考存在显著数值差异，FP32 转换复测仍未解决。此处使用 SUNRGB-D 模型部署语义感知，其精度和全景质量已有完整数据集评价。相关协议和异常详情见文档 15。

### 为什么理论算力与模型加速比不同 {#case6-npu-msprof-analysis}

20T 与 8T 的标称算力之比为 2.5，整网执行期间还包含向量计算、片内外数据搬运和任务同步。实际 msProf 的 8T/20T 对照显示，八组当前感知模型配置在 20T 上加速 1.32～2.12 倍，而 PointNet++ 的两个 20T OM 均略慢。只有在相同模型、输入和任务形态下才能用这些比值讨论硬件效果。

<!-- pdf-figure-here -->

![8T 与 20T 的 Conv2D 和 AI Vector 类任务耗时对比](./img6/npu-operator-time.png){.case6-benchmark-chart width=143mm}

*图13　Conv2D 与 AI Vector 类任务耗时对比。色条量程为 225 ms。*

<!-- pdf-figure-here -->

![BARRIER 累计耗时、整网占比及实际加速倍数](./img6/npu-barrier-speedup.png){.case6-benchmark-chart width=143mm}

*图14　BARRIER 同步开销与整网实测加速比。四列色条量程分别为 30 ms、30 ms、30% 和 2.5 倍，虚线对应理论算力倍率 2.5。*

主要瓶颈有三类。第一，卷积和向量运算的加速比例不同，数据布局转换与搬运同样占用时间。第二，BARRIER 同步等待在 20T 的多个网络中明显增加，例如 DFNet 的累计等待约 21.5 ms，占整网延迟约 25.9%。当前香橙派 20T 固件及 CANN 调度的具体影响仍需控制变量实验确认。第三，PointNet++ 的 8 个 Expand 任务由 AI CPU 执行，在 20T 上耗时增加，抵消了卷积和向量加速。

分析 msProf 时应将算子时间、任务同步和整体迭代时间区分开，再解释实际加速比；存在重叠的时间区间需要按设备时间线对齐。完整算子级记录与测量口径见文档 15。

### 静态实车感知方案与资源验证 {#case6-npu-final-selection}

静态实车联调首先选择 EMSANet SUNRGB-D 640×480 和 DR-SPAAM，分别验证物体实例与人员感知能力，也检验两个推理进程共享 NPU 的资源开销。移动建图时的模型选择还需要结合后面的实车对照。

EMSANet 能同时输出类别与实例，适合实物语义建图；DR-SPAAM 利用时序信息进行人员检测，适合作为轨迹跟踪器的观测来源。只要求类别语义时，可换成 ESANet；仅需单帧雷达人员检测时，可选择延迟较低的 DROW3。DFNet 用于近距离深度补全，PointNet 和 PointNet++ 用于三维点级语义与关键帧分析。这些辅助任务按需启用。

静态联调已在 8T/8 GB 实车上运行。RGB-D 相机采集分辨率为 320×240，预处理到模型固定分辨率，语义体素为 5 cm。两个推理工作进程各自执行 CPU 前后处理，使用同一 NPU 的共享执行锁，每种模型最多一个在途请求。目标频率为 EMSANet 0.5 Hz、DR-SPAAM 1 Hz，实测分别达到 0.493 Hz 和 0.969 Hz。65 秒联合感知实测 CPU 平均 49.46%、NPU AICore 抽样均值 27.83%、最低可用 RAM 4613 MiB。

开启桌面 RViz2 的 60 秒静态联合感知测试中，实车 CPU 平均占用 55.26%，最低可用内存 4551 MiB。8T 在此条件下仍有内存余量。其他显示方式及实时 SLAM 的独立资源测试见工程文档 22。后面的七轮移动实验进一步观察单模型与导航联合运行的资源上限，实车物体位置精度和人员轨迹精度仍需独立标注验证。

### 静态语义地图操作与观察 {#case6-npu-static-slam}

实验模型使用 `models/manifest.json` 所列固定版本的 8T OM，`vision/semantic_models.py` 同时核对字节数和 SHA-256。教师须提供获权使用的模型文件或 Hugging Face 访问权限。实验模型的公开分发授权和独立发布复现仍待完善。

静态实车联调须先完成传感器驱动和 ROS 2 Humble 环境准备，确认原导航与运动控制进程已经停止、小车停驱。由教师准备两份指定 8T 模型后检查：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/download_models.py --list
python scripts/download_models.py --model emsanet --check
python scripts/download_models.py --model dr-spaam --check
```

如果缺少模型，可在教师授权的 Hugging Face 登录环境中使用 `python scripts/download_models.py --model emsanet` 下载指定模型，再执行离线检查。先使用现有导航入口进行禁驱语义实验，每次选择一种模型：

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --depth-width 320 \
  --semantic-model emsanet --rgb-preview --check-seconds 90
```

电脑端启动 RViz2：

```bash
bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10
```

在电脑端查看 `Live map`、`Semantic voxels`、`Semantic objects`、`Model preview` 与 `Astra S live RGB`。在开发板另一终端使用前面的 ROS 域配置查询 `/perception/semantic_points` 的发布者和频率，并用 `npu-smi info` 观察 NPU 占用。结束前一会话后，将模型参数改为 `dr-spaam`，观察 `Person tracks` 显示中的逐帧人员候选点。RGB-D 模型可用 `fusion`、`depth` 或 `lidar --perception-rgbd`，人员检测模型要求 `lidar` 或 `fusion`。模型切换后重新开启 RViz2，以清除上一轮地图中保留的显示对象。

若要在停放的小车上观察固定雷达坐标中的短期人员轨迹，可结束所有导航会话，使用专门的静态对照入口（会话目录必须是新目录）：

```bash
env -u RMW_IMPLEMENTATION -u CYCLONEDDS_URI \
  ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=0 \
  bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/classroom-semantic-compare 90 emsanet dr-spaam
```

该脚本按模型分别进行纯传感器测试，固定时长后清理本轮进程，不启动底盘驱动。测试时电脑可使用 `bash ros2/rviz/run_live.sh --semantic-static board-user@192.0.2.10` 观察静态语义结果。此模式采用固定地图坐标系，实时 SLAM 地图叠加及资源联合实测的既有记录见文档 22。下一节进一步记录移动导航与单模型三维地图的实测结果。

教师应指导学生分别记录公开数据集精度、推理延迟以及实车话题频率、资源占用和物体位置误差，并解释为什么显示中的人员候选数不能作为真实人数。完整的模型校验值、各轮实测结果及原始报告索引见[模型测试与选型记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/15-r550-npu-multisensor-model-plan.md)和[实车语义建图记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/22-r550-semantic-mapping-and-dynamic-tracking.md)。

### 移动三维建图与七种模型对照 {#case6-mobile-3d}

在同一室内场地，以 M10P 激光雷达、轮式里程计及 IMU 完成定位、二维 SLAM、Nav2 导航和碰撞监控。Astra S 的 RGB-D 数据独立送入 OctoMap 和每轮选定的 NPU 模型。OctoMap 通过深度点云的射线更新三维占据体素，语义分割模型则在相同地图坐标系中累计带类别颜色的体素。这样可以在 RViz2 中同时观察二维导航图、三维几何和模型识别结果。

在教师现场监护下，确认小车位于标记原点、路线畅通，先完成禁运动检查，再执行下列移动任务。每次仅启用一种模型，其他参数一致：

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --perception-rgbd --perception-3d --rgb-preview \
  --localization wheel-imu --depth-width 320 \
  --octomap-resolution 0.05 --octomap-hz 0.25 \
  --semantic-model esanet --semantic-hz 0.25 \
  --explore-radius 2.5 --max-explore-goals 2 --supervised
```

依次将 `--semantic-model` 设置为 `esanet`、`emsanet`、`dfnet`、`drow3`、`dr-spaam`、`pointnet` 和 `pointnet2`。每轮独立建图，结束后回到标记原点。RViz2 中开启 `OctoMap 3D occupancy`、`Semantic voxels`、`Semantic objects`、`Person tracks` 和图像预览，可从三维视角观察空间结构和模型输出。输出文件 `final.bt` 是三维占据地图，RGB-D 与点云模型另外保存 `semantic_map.ply` 和体素类别统计。DFNet 将实测与补全预测点分别着色，DROW3 和 DR-SPAAM 显示逐帧人员候选。

8T 实车对照采用同一房间、相同参数和起点标记。模型有效更新率由实际发布时间计算，ACL 延迟包含主机输入输出拷贝，CPU 为探索与返航阶段的可用 CPU 使用率。三维几何节点数包含 OctoMap 内部节点和叶节点，模型体素数量取各轮最终的累计模型点云。DROW3 和 DR-SPAAM 的输出为人员候选点。

| 模型 | 有效发布帧数 | ACL 均值 ms | 更新 Hz | 运动 CPU % | NPU 抽样均值 % | OctoMap 节点 | 累计模型体素 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 26 | 896.2 | 0.192 | 99.02 | 2.82 | 26288 | 11203 |
| EMSANet | 15 | 794.2 | 0.152 | 98.98 | 2.52 | 22539 | 9787 |
| DFNet | 7 | 155.5 | 0.149 | 97.18 | 0.00 | 20777 | 3274 |
| DROW3 | 21 | 376.6 | 0.242 | 98.73 | 9.00 | 18893 | — |
| DR-SPAAM | 32 | 705.7 | 0.249 | 98.29 | 2.16 | 21615 | — |
| PointNet | 20 | 52.3 | 0.226 | 98.83 | 0.00 | 23274 | 5989 |
| PointNet++ | 11 | 257.9 | 0.121 | 99.33 | 0.00 | 20846 | 381（另存前段 3822） |

![R550 实车 RViz2 三维地图与模型感知结果](./img6/r550-semantic-3d-comparison.png)

*图15　8T 实车移动建图时的 RViz2 地图视窗。蓝色为三维占据体素，彩色点为模型的类别或深度结果，文字、边框及黄色圆柱对应类别、实例与人员候选预测。各图取自实际返航阶段或刚结束时保留的地图。*

![R550 实车二维导航地图及运动轨迹](./img6/r550-semantic-mobile-maps.png)

*图16　以相同米制坐标尺度显示各轮二维导航地图及轨迹。黑色为占据区域、白色为空闲区域、灰色为未知区域，橙线为 SLAM 位姿轨迹，绿点和红叉分别对应起点与结束位置。*

图15 可以直接观察网络输出的空间差异。ESANet 输出墙面、地板和家具等类别，EMSANet 还提供实例框与编号。DFNet 预测深度只在满足近距离输入合同的画面中运行，本轮 32 次请求因无有效近距离深度而未发布，7 帧有效推理中仅产生一个补全预测像素。雷达网络显示的人员候选数量和置信度仍需要人工标注才能评价检测精度。

图16 显示七轮均完成两个探索目标并返航，采用同一探索参数，但自主探索在不同轮次选择的目标和路径可能不同。OctoMap 节点数受相机观察范围、路线与八叉树压缩影响，语义体素数量也受模型输出采样密度影响。PointNet++ 返航时发生一次 SLAM 坐标修正，程序分段保存 3822 个旧阶段体素和 381 个新阶段体素。两阶段点云应按各自坐标阶段查看。CPU 持续接近满载，ESANet、EMSANet 的采集到发布延迟明显增加，PointNet++ 的点云几何前处理平均耗时 6.67 s。表中 NPU 利用率来自离散抽样，短时 ACL 推理可能落在抽样间隔内，因此 0% 的均值仍可能伴随有效 NPU 推理。

测量采用 Ascend310B4 / 8T / 8 GB 实车及 CANN 8.0.0。会话索引和完整统计见[导航集成实测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case6/docs/23-r550-semantic-navigation-integration.md)。

### 七种模型的性能差异与三维建图选型 {#case6-mobile-model-selection}

#### 推理时间为什么与地图更新速度不同

在小车上，推理只是语义建图的一道工序。相机和雷达数据需要经过 CPU 预处理、ACL 输入输出拷贝与模型执行、CPU 后处理，再完成坐标变换、体素累计和消息发布。模型输出从采集到发布的时间可表示为

$$
T_{\mathrm{total}}=T_{\mathrm{pre}}+T_{\mathrm{ACL}}+T_{\mathrm{post}}+T_{\mathrm{other}}
$$

其中 $T_{\mathrm{other}}$ 包含采集后的等待、进程间传输、桥接和发布等剩余开销。RViz2 接收并渲染还需要额外时间。本轮设置 0.25 Hz，意味着相邻调度请求至少间隔 4 s。下表将实车日志按有效发布帧拆分，观察各模型的主要耗时来源。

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

**ESANet** 通过两个编码器分别提取颜色与深度特征，在多尺度层级逐步融合，再由语义解码器恢复像素类别。深度特征有助于区分颜色相近但空间位置不同的墙面、地板和家具。像素分类结果可以直接与有效深度配对并反投影为三维语义点。本轮图15中墙、地板、柜子等形成较连续的类别区域，累计 11203 个类别体素，更新率为 0.192 Hz。其优点是输出结构简单，学生容易理解像素到三维语义体素的过程。局限是同类物体共享同一类别，无法获得独立实例编号。SUNRGB-D 全量评价的 8T mIoU 为 48.18%，ACL 含拷贝延迟为 182.96 ms；移动运行中后处理升至 2.37 s，涉及像素分类、深度投影、采样和预览编码。适合本案例的默认移动类别语义建图。网络结构见[ESANet 论文](https://arxiv.org/abs/2011.06961)。

**EMSANet** 延续 RGB-D 共享特征提取，在语义解码之外增加实例中心、像素偏移、朝向和场景分类等输出。体素仍按语义类别累计，实例输出还需通过中心匹配、分组及三维点统计获得物体范围。图15可见家具实例框和编号，累计 9787 个类别体素。它在相同 SUNRGB-D 数据集上的 mIoU 为 47.99%，与 ESANet 相差约 0.19 个百分点，同时提供 PQ 49.79% 的全景分割结果。代价是模型产物由约 96.47 MB 增至 130.60 MB，数据集含拷贝推理均值由 182.96 ms 增至 224.41 ms。本轮移动 ACL 均值虽低于 ESANet，后处理却增加到 4.31 s，超过 4 s 请求周期，实际更新率降至 0.152 Hz，发布时延 P95 达 9.51 s。两轮自主路径、帧内容与 CPU 竞争情况不同，移动 ACL 时间的排序与固定输入排序不能直接等同于网络结构的快慢。需要观察同类家具的独立实例或进行物体清单实验时，优先选择 EMSANet，宜停车观察或低频采集关键帧。网络结构见[EMSANet 论文](https://arxiv.org/abs/2207.04526)。

两种模型的类别体素总数还受观测路线影响。ESANet 本轮实际路程 4.642 m，EMSANet 为 2.178 m，后者的体素数较少无法单独归因于网络精度。两者在小车上均没有真实逐像素标注，RGB-D 投影误差也受深度有效性、相机标定及定位影响。

#### 深度补全模型的适用距离

**DFNet** 使用带跳跃连接的 U-Net 编码解码结构，通过密集卷积块和各尺度的原始深度信息恢复缺失区域。它输出连续深度值，能够帮助补充透明物体等难以直接获得有效深度的表面。8T 的 TransCG 全量评价 MAE 为 12.61 mm、含拷贝推理均值 114.75 ms；3.21 s 的实车发布时延 P95 也相对较低。然而本案例的部署适配器限定 0.3～1.0 m 实测深度，39 次处理请求中仅 7 次有效（17.9%），其中累计只得到 1 个预测像素。图15的 3274 个累计体素含 3273 个实测体素和 1 个预测体素，绝大部分来自原相机深度。较快的网络执行无法抵消场景距离与输入合同不匹配的问题。应将 DFNet 用于已布置近距离透明或反光目标的独立补全实验，保留测量与预测来源的区别，再通过外部距离量测评价补全误差。网络结构见[TransCG 与 DFNet 论文](https://arxiv.org/abs/2202.08471)。

#### 两种人员检测模型的时序条件

**DROW3** 将二维距离扫描划分为局部距离窗口，经一维卷积提取特征，回归候选人员中心和置信度。当前适配器统一重采样为 1091 束，在 CPU 完成窗口构造及候选合并，再把位置投影到地图。图15中黄色圆柱表示人员候选，圆柱的三维高度来自显示标记的尺寸设置。DROW3 在 JRDB 全量评价中 AP@0.5 m 为 82.86%，含拷贝推理 363.28 ms；移动时 ACL 均值 376.6 ms，发布频率 0.242 Hz，接近设定的 0.25 Hz。单帧模型无跨帧记忆依赖，适合本轮低频移动人员候选展示，但遮挡与相似家具轮廓可能产生错误候选。网络原理见[DROW 人员检测论文](https://arxiv.org/abs/1804.02463)。

**DR-SPAAM** 在局部扫描特征上增加空间注意力和递归记忆，通过相邻扫描的特征关联增强连续人员检测。JRDB AP@0.5 m 为 84.85%，比 DROW3 高 1.99 个百分点，但含拷贝推理也增至 426.28 ms。本轮移动 ACL 均值 705.7 ms，发布频率 0.249 Hz。两轮平均候选数分别为 9.71 和 8.84，实际人员数量未知，候选数差异须通过标注确定误检、漏检和定位误差。尤其需要注意 `semantic_static_worker.py` 中的记忆重置条件，扫描间隔达到 2.5 s 时，网络重新初始化记忆。复核本轮 32 帧日志，31 次相邻扫描间隔为 2.84～5.75 s，中位数 4.00 s，由此可知每次调用均满足初始化或重置条件。本轮只能观察它的低频人员候选输出，不能由此证明连续时序特征的增益。希望讲解其时序能力时，应优先使用静止雷达模式下实测接近 1 Hz 的设置，检查时间间隔与状态连续性，再评价跟踪效果；移动坐标中的连续人员轨迹仍须专项验证。网络原理见[DR-SPAAM 论文](https://arxiv.org/abs/2004.14079)。

两种雷达网络均只有人员检测结果，蓝色 OctoMap 仍由 Astra S 实测深度生成。人员候选的位置和高度标记、三维几何地图与物体类别分割分别反映不同能力，应采用各自的评价指标。

从算子角度还可以解释一个容易忽略的现象。DROW3 的 8T OM 约为 3.37 MB，虽然小于 ESANet 的 96.47 MB，但是它针对 1091 个局部扫描窗口执行密集卷积。8T 固定输入的 msProf 整网迭代时间为 361.09 ms，其中 Conv2D 任务累计 202.31 ms。DR-SPAAM 还显式传入和返回形状为 $1\times1091\times256\times14$ 的记忆特征，单份 FP32 状态约 15.64 MB，因此状态处理也增加了计算与数据传输需求。衡量模型速度时需要同时关注算子工作量、中间张量及数据布局，而模型文件大小主要反映部署资产规模。

#### 点云分割模型的局部几何成本

**PointNet** 直接对点的 XYZ、颜色和归一化坐标进行共享逐点网络计算，使用对称最大池化获得一个点块的全局特征，再结合逐点特征预测 13 类室内语义。没有显式的多层邻域查询，因而 ACL 执行速度较快。本轮 ACL 均值仅 52.3 ms，更新率 0.226 Hz，累计 5989 个三维类别体素。其缺点是单次全局池化对细粒度邻域关系的建模有限，当前 CPU 预处理从有效深度点选取一个 1 m 平面点块并采样至 4096 点，因此图15中的模型着色区域受到采样范围限制。8T 的 S3DIS Area 5 mIoU 为 43.18%，含拷贝延迟 42.47 ms/块。若教学目标是直接理解三维点云分割、体验快速 NPU 推理和点级类别映射，PointNet 更适合移动演示。网络原理见[PointNet 论文](https://arxiv.org/abs/1612.00593)。

**PointNet++** 将 PointNet 扩展为分层局部特征提取网络，按不同尺度采样中心、搜索球形邻域并逐层聚合，再通过邻居插值将特征传播回原始点。局部建模提升了 S3DIS Area 5 mIoU 至 52.88%，比 PointNet 提高 9.71 个百分点。模型在当前移植中需要 CPU 准备四层几何索引、偏移与插值共 16 路张量，再由 NPU 完成分割网络计算。因此它的 OM 仅约 2.65 MB（PointNet 约 7.66 MB），实车运行却更慢。移动时 CPU 前处理均值达到 6.67 s，占前处理、ACL 和后处理三项合计约 95.5%；实际更新率 0.121 Hz，为七个模型中最低。图15显示了分段前累积的局部语义点云，最终因为 SLAM 坐标修正形成两个地图段，前段 3822 个、新段 381 个体素。分段保护与模型分类精度属于不同现象。PointNet++ 的优势更适合停车采集或离线处理关键帧，学生可在相同点块上与 PointNet 比较边界细节和 mIoU。网络原理见[PointNet++ 论文](https://arxiv.org/abs/1706.02413)。

#### 按任务启用模型的最终建议

综合公开数据集质量、实车三维效果、运动资源及处理时延，在现有 8T 实车上采用纯雷达导航和独立 RGB-D OctoMap 作为共同配置，每次选择一种模型进行演示。

| 教学任务 | 首选模型 | 选型依据与运行方式 |
| --- | --- | --- |
| 移动室内类别语义地图 | **ESANet** | SUNRGB-D 类别精度接近 EMSANet，累计类别地图较直观，按本轮 0.25 Hz 请求启动。 |
| 家具实例与空间范围展示 | **EMSANet** | 可提供实例、朝向与场景信息，优先停车或低频关键帧。 |
| 低频移动人员候选显示 | **DROW3** | 单帧推理更轻，无跨帧状态间隔要求，适合当前 0.25 Hz 移动对照。 |
| 连续人员检测与轨迹教学 | **DR-SPAAM** | 在连续扫描下具备时序优势，使用静止雷达约 1 Hz 的方案，并核查记忆状态连续性。 |
| 近距离透明物体深度补全 | **DFNet** | 在有效深度满足 0.3～1.0 m 合同时独立启用，验证预测深度误差。 |
| 移动三维点级语义 | **PointNet** | ACL 均值最短，适合稀疏关键点着色与点云分割入门。 |
| 静态或离线精细点云分割 | **PointNet++** | 同数据集分割精度更高，接受较大的几何预处理时间。 |

默认课堂路线先运行 ESANet 获得直观的室内三维类别地图，再切换 PointNet 比较直接点云分割的运行特点；如果需要完整物体实例信息，增加 EMSANet 静态观察。人员检测选择 DROW3 或 DR-SPAAM 取决于实际扫描间隔，DFNet 与 PointNet++ 作为独立专题。由于各单模型移动实验中 CPU 已接近饱和，7 个网络同时开启的运行能力需要重新实测。当前推荐的语义结果用于地图感知展示，导航与碰撞保护使用现有实测传感器链路。

## 实验总结与迁移练习 {#src-experiment-case6-h34}

完成本案例后，按阶段提交实验记录。

1. ROS 2 通信。列出节点与话题，说明激光扫描、里程计、地图和 TF 的关系，在 RViz2 中检查数据与坐标一致性。
2. 几何建图。比较 5 cm 与 2.5 cm 体素的地图细节、点云频率和计算负荷，解释未知区域、真实物体尺寸与定位误差的关系。
3. 自主导航。在教师监护下记录一轮探索与返航的任务状态，说明地图坐标残差与独立定位误差的区别。
4. NPU 语义感知。结合图11～图16选择一个 RGB-D 分割模型和一个人员检测模型，解释网络结构、精度、三维效果、端到端延迟与资源的取舍；使用同一传感器点块比较 PointNet 和 PointNet++ 的前处理比例，观察导航集成中的语义点及人员候选，再比较独立静止测试的短期轨迹，记录错误类别、遮挡及实际更新频率。

可用 ChatGPT 或 DSH 辅助阅读对应模块和解释日志。例如，请工具在案例目录内梳理深度图、`CameraInfo`、点云与地图的处理链，列出实际运行的话题及验证命令，再根据自己的实验输出判断哪个环节出现瓶颈。所有结论应以本次采集的实测记录为依据。
