# 案例 6：智能小车

## 智能小车的应用背景与技术发展 {#src-experiment-case6-h1}

在室内巡检、物资配送和服务机器人等场景中，移动机器人需要在没有卫星定位信号的空间里完成自主行动。面对陌生房间，它首先要回答“我在哪里、周围有什么、哪些地方能够通行”，然后才能选择目标、规划路线并控制车轮。桌椅摆放变化、人员走动、传感器遮挡和车轮打滑都会使这个过程变得复杂。

完成这一任务需要把感知、定位、建图、规划和控制连接起来，而不能只让某一个模型识别出图像中的物体。本案例以一台真实室内小车为载体，让学生观察传感器数据如何变成地图，地图和机器人位姿如何支持自主探索，以及边缘计算设备如何在有限资源下增加语义感知。这样的练习既能帮助理解机器人系统，也能帮助分析定位误差、计算负载和运行安全等工程问题。

近年来，与本案例相关的研究主要集中在以下方向：

- **多传感器融合与稳健定位**：结合激光雷达、相机、轮式里程计和惯性测量，利用不同传感器的互补信息减轻遮挡、光照变化或车轮打滑的影响；融合后的效果仍取决于标定、时间同步和环境条件。
- **语义地图与场景理解**：在几何地图中关联物体类别或实例，让机器人不仅知道障碍物在哪里，还能表达观察到的物体是什么。开放环境中的新类别、遮挡和跨帧关联仍是研究难点。参见[开放世界语义SLAM综述](https://doi.org/10.3390/s25164994)。
- **动态环境中的地图维护与导航**：人员和物体的位置会变化，机器人需要区分短时观测与可长期使用的地图信息，并在运动中处理动态障碍。参见[动态环境中移动机器人导航综述](https://doi.org/10.3390/s25113394)。
- **资源受限设备上的实时协同**：在边缘设备上协调传感器采集、定位、导航和模型推理，权衡地图细节、更新频率、计算开销与系统稳定性。不同任务可以按需分配到车载设备或外部计算机。

这些方向仍在持续发展。本案例选择其中适合教学和实车观察的部分：使用实际传感器和ROS 2完成建图与导航，按需运行语义模型，并通过实验理解精度、实时性和资源占用之间的关系；它不以解决开放世界识别或长期自主运行等研究问题为目标。

### 实车硬件与案例任务

本案例使用轮趣科技R550差速底盘，车载香橙派昇腾310B 8T开发板负责运行机器人程序。底盘提供运动执行与轮式里程计，M10P激光雷达提供周围障碍的二维扫描，Astra S RGB-D相机提供彩色图像与深度观测，惯性测量单元（IMU）补充运动信息。图1展示实车的正面和侧前方，读者可以对照辨认传感器、底盘和开发板。

![R550智能小车实车正面与侧前方](img6/r550-chassis-views-book.png){#fig:case6-r550-chassis .case6-textbook-figure width=130mm}

*图1　R550智能小车实车外观。左侧展示激光雷达和深度相机，右侧展示车轮、底盘及车载开发板。*

实验使用ROS 2 Humble连接各功能节点，利用SLAM Toolbox或RTAB-Map建立地图与估计位姿，通过Nav2和探索程序规划运动，并在电脑端RViz2中观察地图、位姿与传感器数据。昇腾NPU按需运行语义分割、点云分割或人员检测模型，为地图补充类别、实例或人员候选；可选的Open3D重建在电脑端融合RGB-D数据。独立1 cm建图与后续融合导航稳定性测试属于不同实验，结果和限制将在相应章节分别说明。

完成本案例后，学生应能够：

- 理解ROS 2节点、话题、服务、动作及TF坐标系在导航系统中的用途。
- 观察二维栅格地图与三维点云，比较不同传感器及SLAM框架的建图效果。
- 在监督条件下完成自主探索与返航，利用RViz2和ROS 2命令分析运行状态。
- 按需启用昇腾NPU感知模型，为几何地图补充物体类别、实例和人员位置，并观察静止条件下的人员运动轨迹。

### ROS 2、SLAM、Nav2和RViz2的关系 {#case6-ros2-architecture}

ROS 2是机器人软件的通信与运行框架，运行在Ubuntu 22.04上。节点通过话题、服务和动作交换消息，分布式通信采用DDS（数据分发服务）。各功能共同组成从传感器到运动执行的闭环。

![ROS 2智能小车整车架构、CPU导航与NPU语义感知支路](img6/board-mapping-flow.png){#fig:case6-board-mapping-flow .case6-textbook-figure .text-flow width=131.4mm}

*图2　智能小车的板端占据建图控制、NPU感知与电脑RViz2显示架构。可选的电脑端Open3D网格链路在后文单独介绍。*

- **SLAM（同步定位与建图）**根据传感器观测和运动估计更新地图，同时计算机器人在地图中的位置。
- **Nav2（导航框架）**读取地图、TF和实时障碍观测，使用规划器、控制器及碰撞监控完成目标导航。
- **explore_lite（自主探索）**从地图的已知与未知区域边界选择目标，通过Nav2的 `NavigateToPose` 动作提交目标。案例程序还管理任务结束和返航。
- **RViz2（机器人三维可视化工具）**订阅地图、TF、机器人模型和传感器数据。当前电脑端查看器通过SSH单向转发显示指定话题，运动控制在开发板独立执行。
- **昇腾NPU**在启用语义模型时执行OM神经网络推理，CPU负责数据准备、后处理和ROS 2消息发布。Nav2使用实测激光和深度障碍数据；融合模式可选将新鲜人员观测作为附加限速输入，不能将语义候选当作已验证的障碍物真值。

### 从程序入口认识节点 {#case6-ros2-entry}

`native_room.py` 是本案例的实际启动入口。它根据传感器和定位选项启动驱动、EKF、地图节点及Nav2各服务器，检查节点通信和速度链，随后启动探索器。启用语义模型时，在建图节点就绪后启动PyACL工作进程和ROS 2桥接节点，再进入导航任务。

- `ros2/src/ascend_r550_driver/`：R550串口驱动、里程计与底盘运动。
- `ros2/src/ascend_r550_navigation/native_room.py`：选择传感器、启动定位与建图、管理Nav2自主探索和返航。
- `ros2/src/ascend_r550_navigation/config/`：ROS 2通信、SLAM、定位与导航参数。
- `vision/semantic_static_worker.py`：读取感知输入，通过PyACL执行指定OM模型。
- `ros2/src/ascend_r550_navigation/semantic_static_bridge.py`：订阅图像或雷达消息，将推理结果转换到地图坐标并发布。
- `ros2/rviz/run_live.sh` 与 `map_relay.py`：启动电脑端Docker RViz2，并单向转发板端显示所需话题。
- `ros2/rviz/mesh_fusion.py`：可选的电脑端Open3D RGB-D表面融合节点，将实测几何与模型语义关联后发布给RViz2。

在导航程序中，`--sensor lidar`、`--sensor fusion` 和 `--sensor depth` 分别选择纯激光雷达、雷达与深度融合，以及纯RGB-D。

`--localization wheel-imu` 在雷达和融合模式下使用EKF与SLAM Toolbox；`--localization rtabmap` 使用EKF运动先验及RTAB-Map。纯深度加 `wheel-imu` 使用EKF与OctoMap作为轻量基线。

默认底盘禁驱，使用 `--supervised` 才启动受监督的运动任务。

### ROS 2话题与坐标变换 {#case6-ros2-topics}

激光雷达测到正前方有一面墙。小车原地转向后，墙在雷达视野中的方向变了。为什么在RViz2的地图上，两次扫描得到的墙面轮廓仍能重合？

#### 节点怎样交换信息

雷达持续发送扫描数据，底盘按请求切换驱动状态，导航程序则需要在行驶中报告进度。表1列出了这三种任务在ROS 2中使用的通信方式。

**表1　小车导航中的三种通信方式**

| 方式 | 小车导航中的例子 |
| --- | --- |
| 话题 | 雷达通过 `/scan` 持续发布扫描数据，建图节点通过 `/map` 发布更新后的地图。 |
| 服务 | 底盘驱动通过 `/ascend_r550_driver/enable` 接收使能或禁驱请求，并返回处理结果。 |
| 动作 | Nav2通过 `/navigate_to_pose` 接收导航目标，在行驶中反馈进度，任务结束时返回结果。 |

#### 雷达测量点怎样落到地图上

雷达测得的是障碍物相对雷达的距离和方向。要把测量点画到地图上，RViz2需要查询扫描时刻的坐标变换（TF）。以墙上的一个点为例，可以分三步理解这个过程。

1. **从雷达到车身。** 雷达坐标系 `laser` 的原点位于车身坐标系 `base_footprint` 原点前方12.1 cm。若墙上的测量点在雷达正前方1 m处，换算到车身坐标系后，该点的前向距离就是1.121 m。
2. **从车身到局部里程计坐标系。** 扩展卡尔曼滤波器（EKF）融合轮式里程计数据 `/odom` 和惯性测量数据 `/nav_imu`，连续估计车身在 `odom_combined` 中的位置和朝向，并通过话题 `/odom_combined` 发布估计结果。
3. **从局部里程计坐标系到地图。** 里程计误差会随行驶逐渐累积。SLAM Toolbox或RTAB-Map利用环境观测修正局部坐标系与地图坐标系 `map` 之间的变换，使不同时刻测得的墙面轮廓尽量重合。

在[纯雷达禁驱实验](#case6-first-navigation)中，将RViz2的固定坐标系（Fixed Frame）设为 `map`，观察激光扫描点是否沿着地图上的墙面分布。如果能收到扫描数据，画面中却看不到扫描点，先检查雷达到地图的坐标变换是否完整，再核对扫描时刻是否有可用的变换。

## 激光雷达定位与二维建图 {#case6-r550}

R550的轮式里程计给出位移估计，惯性测量单元（IMU）提供角速度，扩展卡尔曼滤波（EKF）融合两者作为运动先验。激光雷达通过匹配周围障碍的扫描建立地图并修正位姿。ROS 2的TF坐标变换把地图、车身和传感器坐标关联起来。在禁驱状态下，先核对车身坐标系的前向和传感器安装方向。若正前方的障碍出现在地图侧面，先检查传感器到车身的坐标变换。

### 纯激光雷达地图的含义 {#case6-lidar-mapping}

二维激光雷达在固定高度扫描，通过同步定位与建图（SLAM）将扫描和位姿更新到占用栅格。下图来自8T开发板实际完成的五目标探索。

![本次保存的纯激光雷达房间地图](img6/pure-lidar-map.png){#fig:case6-pure-lidar-map .case6-compact-figure}

*图3　纯激光雷达房间占用栅格地图。白色为空闲，黑色为占用，灰色为未知区域；已知格占39.12%。*

该地图分辨率约4 cm，已知格占39.12%。五个目标成功说明实验达到设定任务数量，判断全房间覆盖还需要观察未知区域。

### 定位、路径规划与控制 {#case6-lidar-map-stack}

SLAM Toolbox在线更新二维地图 `/map`，EKF提供连续运动估计。Nav2全局代价地图结合占用栅格、实时障碍及膨胀区域确定通行代价，局部代价地图随机器人移动更新附近障碍。

探索器 `explore_lite` 从已知空闲区与未知区的边界选择目标，向 `bt_navigator` 提交 `/navigate_to_pose` 动作。行为树组织 `planner_server` 计算路径、`controller_server` 跟随路径以及必要的恢复动作。

小车从收到速度指令到实际运动，需要经过三个环节。

1. 控制器将速度指令发布到 `/room/nav_vel`，速度平滑节点限制速度变化，向 `/room/smoothed` 发布结果。
2. 碰撞监控节点检查激光扫描和深度障碍物，向 `/room/safe_cmd_vel` 发布经过安全检查的指令。
3. 底盘驱动执行指令，新的里程计数据回到EKF，供下一轮定位使用。

融合模式通过 `/room/depth_navigation` 补充深度观测。启用深度记忆后，导航还会使用融合地图 `/room/fused_map`。

SmacPlannerHybrid在位置和车头方向共同构成的状态空间中搜索满足最小转弯半径的路径。使用REEDS_SHEPP运动模型时可在狭窄空间前进和倒车。控制链通过碰撞预测、速度平滑和底盘独立保护检查运动指令。遇到TF过期、无可达目标或传感器故障时，应暂停、重新规划或停止任务。排查时先确认定位是否仍在更新，再看目标点是否落在可通行区域。定位失效时，单独更换目标点无法恢复导航。

### 二维雷达的感知盲区 {#case6-lidar-map-limits}

当前车载雷达扫描面离地约0.22 m，低于扫描平面的鞋、线缆、门槛或宠物可能没有雷达回波。透明反光目标也可能漏检。单层二维地图无法表达悬空物、台阶、物体高度和人员语义。轮胎打滑和IMU误差还会影响位姿估计。

加入深度相机能够补充前向三维空间信息，但相机也有视场和测距限制。实车运动必须由现场人员监护，且能立即切断驱动。

## RGB-D感知与ROS 2图像通信 {#case6-rgbd-dds}

使用Orbbec Astra S短距离结构光相机补充二维激光雷达的高度信息。相机在ROS 2 Humble中发布16位毫米深度图；按需启用RGB图像，点云由深度图及相机内参计算。导航入口支持640×480和320×240两种深度采集配置，RGB-D模型或RTAB-Map启用彩色及深度对齐。先在RViz2中观察传感器数据，再理解深度感知如何参与导航。

### 深度相机的原理与选型 {#case6-rgbd-camera-selection}

普通RGB摄像头记录每个像素的颜色，深度相机还测量视野中物体表面的距离。RGB-D相机同时提供彩色图和深度图，配合相机内参即可把图像中的像素还原到三维空间。对于智能小车，深度相机可用于补充二维雷达的高度信息，并为物体定位、空间检测和三维地图提供数据。

常见深度测量方案有三类：

**表2　深度感知技术及适用条件**

| 技术 | 工作原理 | 主要使用条件 |
| --- | --- | --- |
| 结构光 | 向物体投射已知红外图案，利用图案的变化计算距离 | 适合室内近距离测量；强环境红外光可能影响结果 |
| 双目立体视觉 | 匹配左右两个图像的对应像素，利用视差恢复深度；主动双目额外投射红外纹理 | 依赖图像匹配质量、基线和光照条件 |
| 飞行时间（ToF） | 测量发射光与接收反射光之间的飞行时间或相位变化 | 可用于无明显纹理表面，但受反射率、多路径干扰等因素影响 |

对于经过校正的双目相机，深度 `Z = fB/d`，其中 `f` 为焦距（像素），`B` 为两镜头基线，`d` 为左右图像的像素视差。基线和内参影响测距范围与精度。

本案例选用经过实车验证的Orbbec Astra S结构光相机，其厂家标称测距范围为0.4～2 m，采用USB 2.0接入。在更换相机时，应核对近距离盲区、视场、USB带宽和ROS 2 Humble ARM64驱动，并分别验证相机采集与模型推理。可先固定分辨率和帧率，分别订阅彩色图和深度图，再同时订阅两者。若单独显示正常、同时显示时掉帧，应检查USB链路负载。

### Astra S驱动接入 {#case6-rgbd-driver}

本案例使用Ubuntu 22.04、ROS 2 Humble和 [ros2_astra_camera](https://github.com/ar-robotics/ros2_astra_camera/commit/4589ff05de252d3f15cfceea16df678daad7c922) 的ARM64 OpenNI2驱动。首先执行 `lsusb -d 2bc5:0402` 确认相机已被识别，然后安装ROS 2系统依赖、配置USB访问权限，并在独立ROS工作空间编译 `astra_camera_msgs` 与 `astra_camera`。

启动驱动后，应重点认识以下原始话题：

**表3　深度相机ROS 2原始话题**

| 话题 | 消息类型与含义 |
| --- | --- |
| `/camera/color/image_raw` | `sensor_msgs/Image`，RGB彩色图 |
| `/camera/depth/image_raw` | `sensor_msgs/Image`，本设备为16UC1毫米深度 |
| `/camera/color/camera_info` | `sensor_msgs/CameraInfo`，彩色相机内参，用于对齐RGB-D模型 |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo`，深度相机内参 |
| `/camera/depth/points` | `sensor_msgs/PointCloud2`，XYZ完整点云，按需启用 |

检查深度图时，先在开发板上列出话题，再确认深度图的发布者和更新频率。

```bash
ros2 topic list
ros2 topic info /camera/depth/image_raw
ros2 topic hz /camera/depth/image_raw
```

按Ctrl+C停止频率统计。测量深度时还要使用已知距离的靶标核对实际单位、有效范围和误差。例如，在本例的毫米深度图中，距相机约1米的平面应读到接近1000的有效深度值。若相差约千倍，先检查毫米与米之间的换算。

### 从板端采集到桌面订阅 {#case6-rgbd-transport}

相机驱动调试曾比较过两种远程显示方式。SSH转发需要额外序列化及重新发布消息，独立的 `astra_preview` 实验采用ROS 2 DDS单播，让Docker中的RViz2直接订阅开发板上的话题。图4和表4记录这一相机预览实验。

![Astra S深度相机到RViz2的DDS数据链路](img6/rgbd-dds-flow.png){#fig:case6-rgbd-dds-flow .case6-compact-figure width=74.0mm}

*图4　独立相机预览实验中，Astra S数据经DDS单播传输至RViz2。*

RGB与深度预览使用JPEG和compressedDepth传输，图像分辨率均保持640×480。预览点云由降采样后的深度图及同步的相机内参生成。初次采用横纵各4倍降采样，网络继续优化后采用横纵各8倍降采样，预览点云为80×60。原始深度图保持完整，可在昇腾310B板端进行计算；需要完整XYZ点云时可启用对应组件。

ROS域采用78，两端配置Cyclone DDS静态对等地址和单播端口，并为Docker映射UDP端口26910～26929。配置和启动脚本位于 [astra_preview](https://github.com/zhouxzh/Ascend310B/tree/main/samples/case6/ros2/astra_preview)。在板端将 `board.xml` 复制为 `board.local.xml`，在电脑端将 `docker.xml` 复制为 `docker.local.xml`，再将副本里的示例IP修改为实际板卡和电脑地址。启动脚本优先读取本地副本，副本不会被Git跟踪。

### 两种显示方式的实测对比 {#case6-rgbd-benchmark}

同一块Ascend310B4 / 8T板通过Wi-Fi连接电脑，桌面订阅端接收频率如下。两组DDS配置均使用单客户端18秒采样。

**表4　不同传输方式的实测接收频率**

| 数据 | SSH转发（Hz） | 初次DDS（Hz） | DDS继续优化（Hz） |
| --- | ---: | ---: | ---: |
| RGB图像 | 1.63 | 9.49 | 15.03 |
| 深度图像 | 1.87 | 16.75 | 13.70 |
| 点云 | 1.29 | 3.92 | 16.20 |

压缩RGB与深度预览并将预览点云降至80×60后，桌面点云接收频率由SSH的1.29 Hz提升到DDS优化后的16.20 Hz。但RViz2渲染约31 FPS，即使没有新消息，也可以重复绘制最近的数据。学生应区分传感器采集频率、网络接收频率和渲染频率。

该相机预览实验中板端至电脑的TCP接收吞吐为44.84 Mbit/s，可作为当时网络条件的参考。实际方案可在板端运行模型，并按需求将压缩RGB-D发往电脑重建；联合导航负载下的吞吐和稳定性需要单独测量。比较传输方案时，让相机观察同一场景，固定分辨率和帧率，同时记录发送端的帧率与接收端的帧率。只有接收端变慢时，再检查网络和解码开销。

## 从深度图到三维占用地图 {#case6-rgbd-mapping-dataflow}

上一节测试了相机图像怎样传到电脑。本节将所有三维建图计算放在昇腾310B，电脑仅使用RViz2显示板端输出。学生需要观察从深度图到点云、体素和导航的整个数据处理过程，理解为什么采集分辨率、点云密度、地图分辨率及传输频率是不同参数。

### 计算原始深度数据量 {#case6-depth-frame-size}

Astra S在相机内部计算深度，通过USB向开发板输出 `16UC1` 图像，即每个像素使用16位无符号整数表示深度。本案例的深度单位为毫米，例如数值800表示约0.8 m，无效像素按驱动定义处理。

只考虑原始像素，宽度 $W$、高度 $H$、每秒 $f$ 帧的深度图，单帧大小为 $B=W\times H\times 2$，数据速率为 $Bf$。

**表5　深度图分辨率与理论数据量**

| 分辨率 | 像素数 | 单帧（B） | 30 Hz（MB/s） | 30 Hz（Mbit/s） |
| --- | ---: | ---: | ---: | ---: |
| 640×480 | 307200 | 614400 | 18.432 | 147.456 |
| 320×240 | 76800 | 153600 | 4.608 | 36.864 |

这是按16位图像格式和设备配置帧率计算的载荷，不含ROS消息头及协议开销。将横纵各减半，原始像素量降为四分之一。学生应验证实际话题帧率，因为设备的配置帧率与应用侧接收频率可能不同。

前面测得板端到电脑Docker的TCP吞吐为44.84 Mbit/s。如果按30 Hz原封不动地传输640×480深度图，单是深度像素的理论数据率已超过本次链路吞吐。这样的数据适合先在板端处理，再按RViz2的显示需求发送必要的数据。

### 深度图、点云和体素之间的关系 {#case6-depth-to-point-cloud}

设深度图中像素坐标为 $(u,v)$，把实际深度换成米 $Z$，结合深度相机内参 $f_x,f_y,c_x,c_y$，得到相机光学坐标系中的点：

$$
(X,Y,Z)=\left(\frac{(u-c_x)Z}{f_x},\frac{(v-c_y)Z}{f_y},Z\right)
$$

板端真实使用的点云消息 `sensor_msgs/PointCloud2` 中，已有预览实测每个采样位置占16 B（包含XYZ坐标及布局填充）。将深度图展开为三维坐标后，每个采样位置的数据量从2 B变为16 B。320×240原始深度图的不同处理方式对应以下数据量。

**表6　点云降采样与单帧数据量**

| 点云分辨率 | 降采样方式 | 每帧采样位置 | 理论每帧点云载荷 |
| --- | --- | ---: | ---: |
| 320×240 | 原始像素投影 | 76800 | 1228800 B |
| 160×120 | 横纵各2倍 | 19200 | 307200 B |
| 80×60 | 横纵各4倍 | 4800 | 76800 B |

实际有效点数还取决于深度有效范围及反射情况。融合导航选择80×60点云，以减少板端投影、碰撞检查和地图更新的工作量。普通融合配置使用5 Hz点云限频；融合导航同时启用板端语义或桌面网格时，相机按步长直接发布导航点云，30 Hz深度采集时步长为5，实际频率须测量。纯雷达导航加独立桌面网格是另一条配置，深度不参与Nav2避障。按5 Hz和表6的消息布局计算，80×60点云理论载荷为3.072 Mbit/s；若同频发送完整320×240点云则为49.152 Mbit/s。这些是理论值，并非所有模式的实测网络速率。

OctoMap进一步将点云融合为三维占用空间。本节从已经验证的5 cm三维体素分辨率出发，再进行2.5 cm对照，每轮都只运行一套板端三维地图。5 cm指最小体素边长，因此墙、桌椅边缘和细小结构在显示时会呈现方块状。点云降采样也可能减少细小物体的可见点。这两项是本案例三维地图细节的明确影响因素，相机测距精度、标定及TF误差仍需要用实物分别验证。

二维SLAM另有4 cm的平面占用栅格，供全局导航使用。每轮实验只使用一种OctoMap体素分辨率，以便比较三维地图细节和资源开销。

### 昇腾310B的板端几何建图 {#case6-board-only-mapping}

结合图2，在下面的板端深度记忆配置中，`native_room.py` 将相机、SLAM、OctoMap和Nav2启动在开发板上。桌面网格配置的处理位置不同，不能将此描述套用于所有启动参数。

- **接收深度图和相机内参**在310B端完成，320×240@30 Hz（采集配置）。
- **计算导航点云**在310B CPU上完成，80×60。普通融合支路将 `/camera/preview/depth/points` 限频到5 Hz后发布 `/room/depth_navigation`；低频RGB-D支路由相机直接发布该话题。下表的历史测量使用先前8 Hz限频配置。
- **定位及二维建图**在310B端完成，SLAM Toolbox，4 cm栅格。
- **三维体素建图**在310B CPU上完成，`--octomap-resolution` 选择5 cm或2.5 cm的单套OctoMap。融合深度记忆模式的 `/room/octomap_points` 配置为0.5 Hz。
- **路径规划、避障与控制**在310B端完成，Nav2、explore_lite与底盘驱动。
- **可视化**在电脑端完成，接收并显示板端已经生成的地图、点云、扫描及TF。

启用 `--depth-memory` 时，三维占用图的二维投影与SLAM原始地图合并为 `/room/fused_map`，供全局规划器和探索器使用；未启用时不能假定存在该融合地图。原始激光和深度点云继续参与实时障碍更新，局部移动窗口中的体素层用于保留近处三维障碍观测。实际导航时电脑通过 `map_relay.py` 单向接收板端话题，优先显示可用的融合地图，并使用低频OctoMap输入点云作为远程点云预览。板端ROS域为90，电脑Docker ROS域为91，容器通过本地ROS 2消息显示地图与机器人模型。板端占据建图、控制和避障均在CPU上运行，NPU神经网络属于可选语义扩展。

### 单分辨率的体素精度对照实验 {#case6-single-resolution-voxel-comparison}

保持相同的320×240深度图、80×60点云和RViz2转发配置，在同一台昇腾310B 8T、同一静止环境分别运行5 cm和2.5 cm的单套OctoMap。每轮禁电建图，节点启动后采样60秒，板端完成地图计算，电脑仅显示。两轮都成功保存地图，底盘没有非零速度写出。

**表7　OctoMap体素分辨率实测对比**

| 实测指标 | 5 cm体素 | 2.5 cm体素 |
| --- | ---: | ---: |
| 导航点云频率 | 6.99 Hz | 6.95 Hz |
| OctoMap平均CPU | 3.56% | 10.48% |
| 占用体素显示快照 | 236 | 761 |
| 保存的三维地图大小 | 2492 B | 10888 B |
| 板端无线平均发送速率 | 1.183 Mbit/s | 1.221 Mbit/s |

CPU的100% 对应一个逻辑核。体素边长减半使OctoMap CPU增加约6.92个百分点，而实际点云频率几乎不变。最终三维地图文件约为原来的4.37倍，无线平均发送速率只增加约3.2%。八叉树可将占用情况一致的子体素剪枝成较大的父体素，所以2.5 cm地图的761个显示体素包含760个2.5 cm体素与一个5 cm父体素。这仍是一棵八叉树。在本轮静止场景下，2.5 cm体素可以显示更细的占用结构，增加的板端计算负担仍然较小，故选取2.5 cm作为本节精细建图实验的单一分辨率。

2.5 cm描述体素空间大小，实际测距精度还受原始深度误差、采样和定位影响。两轮是在相同静止场景独立采集的点云，没有用已知尺寸目标测量真实几何误差。静止比较用于选择体素分辨率，连续运动和返航通过下面的独立实车实验验收。

### 观察三维地图与运动轨迹 {#case6-single-resolution-results}

采用2.5 cm的单套板端OctoMap完成了五目标探索、返航及地图保存。运动过程中OctoMap的平均CPU占用由静止实验的10.48% 增至21.94%，说明地图规模和持续更新会增加实际开销。

![RViz2中导航平面上方的三维障碍物](img6/r550-fused-25mm-rviz.png){#fig:case6-fused-25mm-rviz width=141mm .screen-wide .text-flow}

*图5　二维导航地图与三维障碍物。蓝色小方块表示深度相机测到的障碍物，橙色点标出小车经过的位置。*

沿墙面观察蓝色方块的排列，可以看出障碍物从地面向上延伸的范围。图中最小方块的边长为2.5 cm。若把边长减半，同一立方体区域内可能容纳的方块数会变为原来的8倍。实际占用还取决于已观测到的空间范围。

## 自主探索、返航与建图框架选择 {#case6-lidar-rgbd-comparison}

小车可以只用激光雷达探索房间，也可以把深度相机的观测加入地图。两次实车探索都到达了五个目标，并沿已走过的路线返航。纯雷达模式在返航途中经过五个历史位置，融合模式经过八个。图6展示了融合模式下的行驶路线。

![融合导航时小车实际走过的探索和返航路线](img6/r550-fused-25mm-trace-rviz.png){#fig:case6-navigation-map-comparison width=141mm .screen-wide .text-flow}

*图6　小车探索房间并返回起点。沿橙线看探索路线，再沿粉线看小车如何绕过障碍物返航。*

深度相机可以补充低矮障碍物的高度信息，但前置相机仍有侧后方盲区，处理和传输点云也会增加系统负载。

路径长短、恢复次数和地图覆盖都会影响任务耗时。不同轮次的实测结果可验证系统功能，比较算法性能还需同路线、同起点和多轮复测。例如，一次探索提前结束可能是遗漏了房间。比较用时前，应先检查各次地图覆盖了哪些区域。

### 自主探索、返航与故障恢复 {#smart-car-mission-flow}

小车完成串口、IMU、传感器自检后建立初始地图，探索器选择可达前沿目标，Nav2完成规划、控制和碰撞预测。达到设定目标数、没有可达前沿或长时间无进展后，停止探索并返航。程序优先直接规划到原点，受阻时根据本次轨迹选择历史经过点重新规划。

![智能小车自主探索与自动返航程序流程](img6/smart-car-navigation-flow.png){#fig:smart-car-navigation-flow .case6-compact-figure .text-flow width=112.2mm}

*图7　智能小车自主探索、自动返航及地图保存流程。*

返航位置动作成功表示到达地图中的目标位置。车辆的真实终点偏差还应通过独立定位或停靠传感器验证。故障恢复流程与正常任务流程共用停车、重新规划和停驱保护。

![智能小车驱动保护、任务暂停及自主故障恢复](img6/smart-car-fault-recovery-flow.png){#fig:smart-car-fault-recovery-flow .case6-textbook-figure .text-flow width=141.1mm}

*图8　智能小车驱动保护、任务暂停与故障恢复流程。*

正常控制的速度平滑上限为前进0.07 m/s，底盘还独立检查速度、传感器时效和控制源。短时故障须在取消旧动作、确认静止并恢复传感器后重新使能，持续故障则保持停驱。重新使能前，先确认旧目标已取消、速度指令归零，再检查传感器时间戳是否持续更新。

### 纯深度相机导航 {#smart-car-depth-navigation}

Astra S的深度视场约58.4°，远小于周向激光扫描，车身转向时未观测的侧后区域仍是未知。SLAM Toolbox接收二维 `LaserScan`，可以将深度点云投影成前向虚拟扫描再接入。由于窄视场、连续扫描重叠不足以及相机无回波，历史实车试验中该配置的二维建图范围有限，定位和转向不稳定，三轮均未完成首个探索目标。

一种轻量基线使用轮式里程计与IMU的EKF位姿累积深度点云，生成OctoMap和二维投影。EKF融合轮速和惯性测量，提供连续位姿，也可以为SLAM Toolbox或RTAB-Map提供运动先验。该轻量基线已完成短距离探索和返航，长期运动中的里程计漂移需要额外定位约束。

### RGB-D SLAM与位姿图优化 {#smart-car-rgbd-slam}

RTAB-Map利用RGB图像特征和对齐深度建立视觉空间约束，通过位姿图优化修正运动估计，并在匹配条件满足时加入回环约束。本案例以EKF为运动先验，使用RTAB-Map优化后的 `map → odom_combined` TF和二维地图进行规划，并通过OctoMap深度投影补充未观测的三维空间。

![RGB-D图优化定位、地图和导航数据流](img6/smart-car-rgbd-slam-flow.png){#fig:smart-car-rgbd-slam .case6-textbook-figure width=111.5mm}

*图9　RGB-D图优化定位、融合地图与导航数据流。*

局部避障使用实时深度障碍观测，未知距离保持无效值。RTAB-Map也支持激光ICP配准，在融合模式下还可利用RGB外观提出回环候选。使用静止状态下的独立激光扫描作为物理位置和航向参考时，纯RGB-D导航过程仍由相机、里程计和IMU完成。

### 三种传感器与两种SLAM框架的实测比较 {#smart-car-three-sensor-regression}

实车试验中，纯激光雷达及雷达与深度相机融合模式均通过SLAM Toolbox和RTAB-Map完成自主探索与返航。纯深度相机使用RTAB-Map或轮速与IMU融合定位配合OctoMap，同样完成探索与返航；历史虚拟扫描接入SLAM Toolbox的试验未完成探索。融合RTAB-Map的返航航向精度仍需改善，各方案的统一返航精度对照留待后续补测。

在同一8T板上，两种框架分别在相同传感器模式下进行了静止禁电联调，采样时间为45秒。

**表8　SLAM建图进程的静止资源占用**

| 模式与指标 | SLAM Toolbox | RTAB-Map |
| --- | ---: | ---: |
| 纯雷达建图平均CPU（%） | 3.32 | 13.59 |
| 纯雷达建图平均RSS（MiB） | 26.18 | 156.96 |
| 融合建图平均CPU（%） | 4.26 | 34.43 |
| 融合建图平均RSS（MiB） | 27.68 | 237.18 |

CPU的100% 对应一个逻辑核心。融合模式的预览配置存在差异，整机CPU须结合相机、规划与其他进程分析。在当前配置下，SLAM Toolbox建图进程较轻量。

纯RGB-D RTAB-Map将地图和外部OctoMap的分辨率调至5 cm，并优化深度缺测恢复后，完整任务的三核平均CPU从98.47% 降至82.97%，最终完成五目标探索及返航，位姿图记录了40条全局回环约束。轮次路径不同，该结果用于说明本案例的降载方案和回环能力。

因此，8T实车默认采用SLAM Toolbox进行激光二维建图，按需增加独立深度避障与三维建图。没有物理雷达且需要视觉定位和回环的实验，采用RTAB-Map。选择方案时先明确是否需要回环修正。若只想知道前方近处是否有障碍，可先检查局部深度观测，无需同时启动三维重建。

## 使用ROS 2与RViz2完成导航实验 {#smart-car-docker-setup}

### 板端与电脑环境准备 {#case6-nav-preparation}

实车实验需要已配置的Ubuntu 22.04、ROS 2 Humble、Nav2、雷达与可选的Astra S相机。教师先在禁驱状态下确认底盘和雷达设备可访问，加载ROS 2 Humble与雷达驱动工作空间，启动雷达后用 `ros2 topic hz /scan` 确认扫描数据持续更新。首次在开发板案例目录安装Python依赖并构建底盘驱动、探索器：

```bash
cd ~/Ascend310B/samples/case6
bash setup.sh
bash ros2/src/ascend_r550_navigation/build_explore_lite.sh
bash ros2/src/ascend_r550_navigation/build_room_driver.sh
bash ros2/src/ascend_r550_navigation/build_room_explorer.sh
```

使用Astra S时，先加载相机驱动工作空间并启动相机。按前文的步骤检查深度帧频率，再对照相机话题表确认彩色图和相机内参齐全。

ROS 2节点使用系统ROS环境，语义推理使用统一的 `ascend` Python 3.9.25和CANN环境。学生先运行禁驱实验，确认地图、TF和速度链，再进行教师现场监护的运动任务。

电脑可以使用Docker RViz2接收板端地图。首次在WSL Ubuntu的案例目录创建镜像：

```bash
docker pull --platform linux/amd64 \
  osrf/ros:humble-desktop@sha256:fb07245b32187d74350be25323d8ad2f8ca5c25c325759911a1eff2267a49c1e
docker build --platform linux/amd64 -t smart-car:humble ros2/astra_preview
```

再次使用时，先在电脑上检查镜像是否存在。

```bash
docker image inspect smart-car:humble
```

若RViz2打开后没有地图，先在容器内运行 `ros2 topic list`。看不到板端话题时检查网络和ROS域编号，看得到地图话题却无法显示时检查固定坐标系及TF。

### 第一次运行：纯雷达与RViz2 {#case6-first-navigation}

确认小车停驱，先在8T板端运行纯雷达模式。在终端执行：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --check-seconds 90
```

在电脑的案例目录另开终端启动显示程序，示例账号和IP替换为实际板卡的登录信息（SSH密钥须已配置）：

```bash
bash ros2/rviz/run_live.sh board-user@192.0.2.10
```

RViz2打开后，查看 `Live map`、`Laser`、`Local obstacle costmap` 和 `R550`，检查地图轮廓、扫描位置和机器人姿态。程序进入探索阶段后保持至少90秒禁驱观测，并检查Nav2是否产生有效速度请求。若场景没有可规划的探索目标，检查可能因无法获得速度请求退出，应查看会话日志和地图边界。

在开发板另一终端连接与原生导航相同的ROS域，核对运行图：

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

保持底盘禁驱，不发送运动或使能请求。按以下顺序检查输出。

1. **定位与建图。** 节点列表应包含 `ekf_filter_node` 和 `slam_toolbox`。坐标查询应返回地图与车身之间的变换。
2. **规划与控制。** 确认 `planner_server`、`controller_server` 和 `bt_navigator` 已启动，再检查导航动作是否有服务端。
3. **安全速度。** 检查安全速度话题的发布者是否为 `collision_monitor`，订阅者中是否包含底盘驱动。

若RViz2没有显示地图，先确认板端正在发布 `/map`，再检查SSH转发和坐标变换。程序结束后，核对退出状态和本轮记录，再开始下一轮。

### 融合建图实验：测量深度数据链路 {#case6-hybrid-mapping-experiment}

保持上述板端 `ascend` 与CANN环境，确认前一会话已结束。使用5 cm OctoMap启动90秒禁驱融合建图。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-width 320 \
  --depth-memory --octomap-resolution 0.05 --check-seconds 90
```

电脑端复用前面的RViz2启动命令，增加 `Astra S 3D point cloud` 与 `OctoMap 3D occupancy` 显示，观察平面地图和三维点云。同时在另一板端终端测量话题：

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

两轮分别采用 `--octomap-resolution 0.05` 和 `--octomap-resolution 0.025`，每轮结束后再启动下一轮。保持场景和其他参数不变。记录点云速率、地图细节及计算负荷。此处未启用语义模型和桌面网格，当前普通融合支路采用5 Hz限频；旧版8 Hz历史实测只作参考。

### 实车实验：运行选定的导航方案

完成静止检查后，由现场教师确认障碍场景与停驱措施。若需要使用RTAB-Map，在已安装ROS 2 Humble的ARM64板端先运行：

```bash
cd ~/Ascend310B/samples/case6
bash ros2/src/ascend_r550_navigation/prepare_rtabmap.sh
```

保持前面使用的 `ascend` 与CANN环境，回到案例目录，每次选择以下一组命令。本实验显式设定5 m探索半径和最多五个成功目标，实际活动范围还受地图、障碍和驱动保护限制。所有运动命令仅在教师现场监护时执行。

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

该命令请求程序协作退出。异常运动时须立即由现场人员切断驱动电源。程序退出后要确认车轮停止，并核对是否还有其他节点持续发布速度指令。

### 可选扩展：实时预览与语音提示 {#smart-car-voice-prompts}

融合导航启动命令和电脑端查看器可以加入 `--rgb-preview`，用于观察实时彩色画面。加入 `--voice` 可在本地播放前进、转向、倒车、返航和任务结束提示，音频为异步播放，控制链独立运行。运行时可使用ROS 2服务 `/room/voice_enabled` 开关播报。切换前先查询服务的请求类型。

```bash
ros2 service type /room/voice_enabled
```

关闭播报后，仍要观察导航状态和底盘反馈。


## 昇腾NPU感知与地图语义显示 {#case6-npu-semantic-perception}

前面的几何地图回答空间是否被障碍物占据、机器人能否通过。当我们在地图上观察桌子、椅子和移动的人时，还需要类别、实物实例和连续位置。R550的M10P提供二维扫描序列，Astra S提供配准的彩色图像、深度图和相机内参。两者通过ROS 2时间戳和坐标变换关联到地图，昇腾310B的NPU为几何数据补充语义信息。

这一扩展的学习目标是根据输入合同、同数据集精度、实际延迟和整机资源决定启用哪些模型，并能利用msProf解释不同算力开发板的性能差异。

### CPU与NPU怎样协同工作 {#case6-npu-pipeline}

在本案例中，昇腾NPU的作用是加速已转换为OM的神经网络。ROS 2传感器通信、SLAM的扫描或图优化、OctoMap、Nav2的规划与控制均由CPU执行。几何导航可以独立运行，语义感知通过 `--semantic-model` 按需启用。

一次RGB-D语义推理由以下程序共同完成：

1. `semantic_static_bridge.py` 订阅彩色图像、对齐深度及 `CameraInfo`，按时间戳匹配输入，并检查采集时刻能否查询到 `map` 变换。
2. `semantic_static_worker.py` 通过Unix socket接收数据，CPU完成模型专用预处理。例如EMSANet将RGB和深度缩放至640×480并归一化。
3. `AclModel` 通过CANN PyACL加载经过SHA-256校验的8T OM，管理设备上下文、输入输出缓冲并执行NPU推理。
4. CPU对模型输出进行类别、实例或人员候选解码。RGB-D语义像素结合原始深度与相机内参恢复三维坐标，桥接节点使用采集时刻的TF转换到 `map`。
5. 桥接节点发布 `/perception/semantic_points`、`/perception/semantic_markers` 或 `/perception/person_markers`，以及模型预览等消息。`map_relay.py` 将可视化话题转发到电脑，由RViz2叠加在实时几何地图上。

NPU模型的推理延迟、CPU前后处理时间和传感器至显示的总延迟属于不同指标。当前导航入口每次只启动一种模型，RGB-D模型默认0.5 Hz，雷达模型默认1 Hz，可通过 `--semantic-hz` 调整至不超过5 Hz。桥接节点限制每种输入最多一个在途推理请求，超出处理能力时降低有效更新频率。模型输出用于可视化和对照实验；融合模式可选用新鲜人员候选作为速度限制，碰撞监控和Nav2的障碍代价地图仍使用实测激光与深度几何。

### 多传感器模型怎样产生语义信息 {#case6-npu-model-principles}

**RGB-D语义分割**

ESANet采用RGB-D双编码器和多尺度特征融合，输出每个像素的物体类别，可结合深度投影到三维地图。SUNRGB-D的37类模型使用640×480固定输入。EMSANet采用RGB-D编码器和多任务解码器，在语义分割之外还输出实例中心、偏移、朝向及场景信息，使地图能够区分同类的不同实物。两者的全分辨率输入相同。

**RGB-D深度补全**

DFNet接收320×240的RGB图像与深度图，利用深度补全网络恢复缺失深度，可用于观察近距离透明物体并生成辅助点云。

FDCT同样接收320×240的RGB-D图像，采用单次聚合卷积模块（OSA）、跨层捷径和融合分支保留细节，并通过像素重排恢复深度图分辨率。它与DFNet组成深度补全对照。本案例的FDCT采用米制深度输入和输出，原始缺失测量置零，输出的预测深度单独用于辅助显示。[FDCT论文](https://arxiv.org/abs/2307.12274)。

**二维激光雷达人员检测**

DROW3使用二维激光扫描的局部距离窗口进行一维分类与回归，预测单帧人员候选的目标中心和置信度。DR-SPAAM在局部窗口的基础上引入上一帧的记忆特征，输出连续人员候选以及供下一帧使用的时序状态，为外部跟踪器提供位置观测。

**三维点云语义分割**

PointNet接收4096个点的XYZ、RGB及归一化位置特征，使用共享逐点网络与对称最大池化，输出13类室内点级语义。PointNet++ 进一步使用分层局部邻域采样、集合抽象和特征传播，将点云及CPU生成的几何张量作为输入，利用局部空间关系提高语义分割精度。

EMSANet将同步RGB-D图像中的像素标记为类别或物体实例，再使用前面学习的深度反投影公式把像素转成三维点，并利用TF变换到地图坐标。实例可以显示类别、位置和空间范围。DR-SPAAM使用时序特征提供人员检测候选。在独立静止感知实验中，雷达位置固定，CPU跟踪器可关联短期轨迹ID、速度和路径。移动实验使用采集时刻的TF将语义点投影到 `map`，通过5 cm体素内的类别投票累计三维语义地图。人员检测模型发布当前帧的人员候选位置，全局连续人员轨迹仍需验证移动坐标关联。

### 模型转换与单次推理性能 {#case6-npu-conversion-and-profiling}

8T（Ascend310B4）和20T（Ascend310B1）使用CANN 8.0.0将同一ONNX分别转换为目标SoC对应的OM。加入FDCT后，与当前室内多传感器感知有关的23份OM（8T 11份、20T 12份）通过实际推理与msProf采集。另有两份历史ResNet18场景分类OM的性能采集记录。PointNet++ 的几何采样计算在CPU预处理阶段完成，采用GatherElements的网络在两档NPU上均完成转换。

DFNet与FDCT均采用320×240固定输入，FDCT含约125万个参数，接收归一化RGB和保留缺失值的米制深度，输出米制深度。FDCT的ONNX导出依据作者权重及论文设计恢复了三个Shortcut Fusion模块，原始训练网络的无参数算子配置仍待源码核实。两种NPU均通过实际推理与数值一致性检查。

固定输入测试分别计量含主机输入输出拷贝的延迟、预载输入后的模型执行与同步延迟，以及msProf设备侧稳态迭代时间。三种统计均未包含传感器采集、语义后处理及显示。

<!-- pdf-figure-here -->

![8T与20T的OM文件大小及固定输入含拷贝推理延迟](./img6/npu-conversion-fixed.png){.case6-benchmark-chart .text-flow width=130mm}

*图10　OM转换产物大小及固定输入含拷贝平均推理延迟。大小与延迟的色条量程分别为150 MB和450 ms。*

<!-- pdf-figure-here -->

![8T与20T预载输入执行和msProf整网迭代延迟](./img6/npu-resident-msprof.png){.case6-benchmark-chart .text-flow width=130mm}

*图11　预载输入执行及同步耗时与msProf稳态迭代延迟对比。色条量程为450 ms。*

图中 — 表示对应档位没有该产物，数值按显示精度舍入。比较两个候选模型时，先确认本板具备相应的模型文件。缺失项不能按零耗时参与排序。

### 同一公开数据集的任务质量与速度 {#case6-npu-dataset-comparison}

语义分割使用类别平均交并比（mIoU），全景分割使用全景质量（PQ），雷达人员检测使用距离容差下的平均精度（AP），深度补全使用平均绝对误差（MAE）和均方根误差（RMSE）。这些指标必须在对应任务和相同数据集内比较。GPU参考机的RTX 5090D使用ONNX Runtime CUDA执行同样本对照。评价使用NYUv2 654张、SUNRGB-D 5050张、TransCG 23524张、ClearGrasp real-test 113张、JRDB 6920帧及S3DIS Area 5的68个房间。ClearGrasp使用最近邻预填充协议。

<!-- pdf-figure-here -->

![8T、20T和5090D在RGB-D分割、深度补全、人员检测及点云分割上的精度](./img6/npu-dataset-accuracy-book.png){.case6-benchmark-chart width=143mm}

*图12　各感知任务的公开数据集精度与深度补全误差对比。色条长度按各组标示的量程绘制，精度越高越好，深度误差越低越好。*

各模型的推理延迟为逐样本含主机输入输出的平均值，CPU前后处理另计。RGB-D分割模型除320×160的ESANet外均采用640×480输入。

<!-- pdf-figure-here -->

![8T、20T和5090D全量数据集推理延迟](./img6/npu-dataset-latency.png){.case6-benchmark-chart width=143mm}

*图13　公开数据集全量评价的逐样本平均推理延迟。色条量程为450 ms。*

跨硬件的结果必须逐任务核对，不能统一视为数值相同。例如，DFNet在TransCG上的MAE为8T 12.61 mm、20T 14.12 mm；PointNet的S3DIS mIoU为8T 43.18%、20T 42.87%。ESANet在NYUv2上缩小输入后，8T mIoU从50.31% 降至20.90%，说明单纯追求低延迟可能明显降低识别质量。PointNet++ 在该点云数据集的分割质量比PointNet更高，同时需要更长的推理时间与CPU几何预处理。

数据协议和模型输出也会影响评价。EMSANet NYUv2的实例中心与软件参考存在显著数值差异，FP32转换复测仍未解决。此处使用SUNRGB-D模型部署语义感知，其精度和全景质量已有完整数据集评价。DFNet和FDCT的图12、图13采用共同的0.3～1.0 m最近邻预填充协议，均完成全部23,524张TransCG和113张ClearGrasp real-test样本的评价。FDCT另按原始0.3～1.5 m米制深度及缺失值协议复验104张TransCG样本，原始协议的全量论文复现作为扩展实验暂缓。相关协议、样本级统计、数值一致性和异常详情见文档15。

共同协议下FDCT在8T、20T的TransCG MAE均为22.27 mm，DFNet分别为12.61 mm和14.12 mm；FDCT的推理时间由DFNet的114.750 ms、86.592 ms降至83.900 ms、60.139 ms。ClearGrasp预填充协议中FDCT的MAE为22.49 mm（两档一致），比DFNet的26.65 mm、23.67 mm更低。对教学选型而言，DFNet和FDCT应结合目标距离、缺失深度输入、误差及延迟共同评价。

FDCT另在独立的 8T/16 GB和 20T/24 GB开发板进行长循环复验，每组预热50次，含拷贝和预载执行分别测量500次，重复三组。含输入输出拷贝的平均延迟为83.762 ms和58.329 ms，三组P95分别处于83.934～84.079 ms和58.987～59.260 ms。该结果用于固定输入性能稳定性的补充评价。

### 为什么理论算力与模型加速比不同 {#case6-npu-msprof-analysis}

20T与8T的标称算力之比为2.5，整网执行期间还包含向量计算、片内外数据搬运和任务同步。实际msProf的 8T/20T 对照显示，含FDCT在内的九组当前感知模型配置在20T上加速1.32～2.12倍，而PointNet++ 的两个20T OM均略慢。只有在相同模型、输入和任务形态下才能用这些比值讨论硬件效果。

<!-- pdf-figure-here -->

![8T与20T的Conv2D和AI Vector类任务耗时对比](./img6/npu-operator-time.png){.case6-benchmark-chart width=143mm}

*图14　Conv2D与AI Vector类任务耗时对比。色条量程为225 ms。*

<!-- pdf-figure-here -->

![BARRIER累计耗时、整网占比及实际加速倍数](./img6/npu-barrier-speedup.png){.case6-benchmark-chart width=143mm}

*图15　BARRIER同步开销与整网实测加速比。四列色条量程分别为30 ms、30 ms、30% 和2.5倍，虚线对应理论算力倍率2.5。*

主要瓶颈有三类。第一，卷积和向量运算的加速比例不同，数据布局转换与搬运同样占用时间。第二，BARRIER同步等待在20T的多个网络中明显增加，例如DFNet的累计等待约21.5 ms，占整网延迟约25.9%，FDCT为12.45 ms和22.1%，两者整网实际加速比分别为1.37和1.48。当前香橙派20T固件及CANN调度的具体影响仍需控制变量实验确认。第三，PointNet++ 的8个Expand任务由AI CPU执行，在20T上耗时增加，抵消了卷积和向量加速。

分析msProf时应将算子时间、任务同步和整体迭代时间区分开，再解释实际加速比；存在重叠的时间区间需要按设备时间线对齐。完整算子级记录与测量口径见文档15。

### 静态实车感知方案与资源验证 {#case6-npu-final-selection}

静态实车联调首先选择EMSANet SUNRGB-D 640×480和DR-SPAAM，分别验证物体实例与人员感知能力，也检验两个推理进程共享NPU的资源开销。移动建图时的模型选择还需要结合后面的实车对照。

EMSANet能同时输出类别与实例，适合实物语义建图；DR-SPAAM利用时序信息进行人员检测，适合作为轨迹跟踪器的观测来源。只要求类别语义时，可换成ESANet；仅需单帧雷达人员检测时，可选择延迟较低的DROW3。DFNet和FDCT用于近距离深度补全，PointNet和PointNet++ 用于三维点级语义与关键帧分析。这些辅助任务按需启用。

静态联调已在 8T/8 GB实车上运行。RGB-D相机采集分辨率为320×240，预处理到模型固定分辨率，语义体素为5 cm。两个推理工作进程各自执行CPU前后处理，使用同一NPU的共享执行锁，每种模型最多一个在途请求。目标频率为EMSANet 0.5 Hz、DR-SPAAM 1 Hz，实测分别达到0.493 Hz和0.969 Hz。65秒联合感知实测CPU平均49.46%、NPU AICore抽样均值27.83%、最低可用RAM 4613 MiB。

开启桌面RViz2的60秒静态联合感知测试中，实车CPU平均占用55.26%，最低可用内存4551 MiB。8T在此条件下仍有内存余量。其他显示方式及实时SLAM的独立资源测试见工程文档22。后面的七轮移动实验进一步观察单模型与导航联合运行的资源上限，实车物体位置精度和人员轨迹精度仍需独立标注验证。

### 静态语义地图操作与观察 {#case6-npu-static-slam}

实验模型使用[教材公开模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6) 中的8T OM。`models/manifest.json` 记录文件摘要，下载器默认使用 `hf-mirror.com`，`vision/semantic_models.py` 在加载时核对字节数和SHA-256。模型按各自上游使用条款使用，独立发布复现仍需板端验收。

静态实车联调须先完成传感器驱动和ROS 2 Humble环境准备，确认原导航与运动控制进程已经停止、小车停驱。由教师准备两份指定8T模型后检查：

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

缺少模型时，可按模型名下载。以8T开发板上的EMSANet为例，下载后按前文的方法离线校验。

```bash
python scripts/download_models.py --model emsanet --tier 8T
```

下载其他模型时，将模型名换为 `dr-spaam` 或 `fdct`。若镜像未同步，可先在当前终端切换到源站，再重试下载。

```bash
export HF_ENDPOINT=https://huggingface.co
```

接下来进行禁驱语义实验，每次只选择一种模型。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --depth-width 320 \
  --semantic-model emsanet --rgb-preview --check-seconds 90
```

电脑端启动RViz2：

```bash
bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10
```

在电脑端查看 `Live map`、`Semantic voxels`、`Semantic objects`、`Model preview` 与 `Astra S live RGB`。

在开发板另一终端使用前面的ROS域配置查询 `/perception/semantic_points` 的发布者和频率，通过会话资源记录观察CPU和内存占用。NPU管理工具安排在独立性能测试阶段使用。

结束前一会话后，将模型参数改为 `dr-spaam`，观察 `Person tracks` 显示中的逐帧人员候选点。

RGB-D模型可用 `fusion`、`depth` 或 `lidar --perception-rgbd`，人员检测模型要求 `lidar` 或 `fusion`。模型切换后重新开启RViz2，以清除上一轮地图中保留的显示对象。

若要在停放的小车上观察固定雷达坐标中的短期人员轨迹，可结束所有导航会话，使用专门的静态对照入口（会话目录必须是新目录）：

```bash
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  "docs/evidence/lesson-static-$(date +%s)" 90 emsanet dr-spaam
```

该脚本自行设置ROS域0、仅本机通信和Cyclone DDS配置，按模型分别进行纯传感器测试，固定时长后清理本轮进程，不启动底盘驱动。在电脑上执行以下命令，通过SSH只读转发观察静态语义结果。请将示例用户名和地址换成实际值。

```bash
bash ros2/rviz/run_live.sh --semantic-static board-user@192.0.2.10
```

此模式采用固定地图坐标系，要观察小车移动时地图如何更新，请按下一节的步骤操作。

教师应指导学生分别记录公开数据集精度、推理延迟以及实车话题频率、资源占用和物体位置误差，并解释为什么显示中的人员候选数不能作为真实人数。将同一人员连续出现的多帧检测框投影到地图，检查它们是否聚集在相近位置，再讨论重复观测怎样影响计数。

FDCT已接入统一模型切换接口。可按以下参数在停车状态开展后续透明物体深度补全实验，先核验本地OM文件，再启动禁电会话。

```bash
python scripts/download_models.py --model fdct --tier 8T --check
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-width 320 \
  --semantic-model fdct --semantic-hz .125 --octomap-resolution .05 \
  --octomap-hz .5 --rgb-preview --check-seconds 90
```

FDCT仅将缺失测量且预测位于0.3～1.5 m的像素作为辅助补全点，分别记录实测深度和预测来源，物理避障继续使用实测传感器。

### 移动三维建图与八种模型对照 {#case6-mobile-3d}

本案例先在板端使用OctoMap维护占据体素，之后增加电脑端Open3D连续表面重建。两者的运行位置和结果不同：前者由开发板CPU维护占据状态；后者将实测RGB-D和采集时刻位姿传给电脑，融合为三角网格。激光雷达、轮式里程计与IMU仍用于定位和导航，模型在板端NPU上按需单独运行。

复现320×240、5 cm板端OctoMap快速路线时，先将小车对齐共同起点，采集独立雷达参考。确认禁电联调、供电及碰撞保护均正常，教师现场监护后依次执行各单模型测试。

```bash
demo=ros2/src/ascend_r550_navigation/semantic_mobile_compare.sh
run="docs/evidence/lesson-octomap-$(date +%s)"
bash "$demo" --capture-origin "$run"
bash "$demo" --board-quick-2m --supervised "$run" esanet
```

每轮只替换第二条命令中的模型名。先完成RGB-D模型的对照，依次换用 `emsanet`、`dfnet` 和 `fdct`。

接着测试雷达模型 `drow3` 和 `dr-spaam`，最后测试点云模型 `pointnet` 和 `pointnet2`。每轮独立建图，复核共同原点后再启动下一轮。

在RViz2中，先打开 `OctoMap 3D occupancy` 观察障碍物分布，再结合图像预览选择显示内容。

- 观察语义分割时，对照 `Semantic voxels` 和 `Semantic objects`，查看物体类别与空间位置是否对应。
- 观察深度补全时，区分DFNet和FDCT画面中的实测点与预测点。
- 观察雷达人员检测时，打开 `Person tracks` 查看逐帧人员候选。

每轮结束时，系统保存三维占据地图。RGB-D与点云模型还会保存 `semantic_map.ply` 和体素类别统计。

![ESANet](./img6/r550-grid-esanet.png){width=23% .figure-group .figure-detail .map-grid}
![EMSANet](./img6/r550-grid-emsanet.png){width=23%}
![DFNet](./img6/r550-grid-dfnet.png){width=23%}
![FDCT](./img6/r550-grid-fdct.png){width=23%}
![DROW3](./img6/r550-grid-drow3.png){width=23%}
![DR-SPAAM](./img6/r550-grid-dr-spaam.png){width=23%}
![PointNet](./img6/r550-grid-pointnet.png){width=23%}
![PointNet++](./img6/r550-grid-pointnet2.png){width=23%}

*图16　小车在八次行驶中保存的二维激光地图。黑色表示障碍物，白色表示已探明的空闲区域，灰色表示尚未探明的区域。每个栅格的边长约为4 cm。*

图16只显示障碍物在地面上的位置。如果桌面和桌腿投影到同一位置，怎样看出它们的高度差？在RViz2中把视角转到侧上方，找到黄色的小车，再沿地面向上看。图17中，蓝色小方块表示传感器测到的障碍物。每个最小方块的边长为5 cm。以FDCT为例，黄色方块表示模型根据周围观测补出的深度。判断哪里有障碍物时，要把预测结果和直接观测分开。

![ESANet](./img6/r550-board-5cm-esanet-view.png){width=28% .figure-group .figure-detail .view-grid}
![EMSANet](./img6/r550-board-5cm-emsanet-view.png){width=28%}
![DFNet](./img6/r550-board-5cm-dfnet-view.png){width=28%}
![FDCT](./img6/r550-board-5cm-fdct-view.png){width=28%}
![DROW3](./img6/r550-board-5cm-drow3-view.png){width=28%}
![DR-SPAAM](./img6/r550-board-5cm-dr-spaam-view.png){width=28%}
![PointNet](./img6/r550-board-5cm-pointnet-view.png){width=28%}
![PointNet++](./img6/r550-board-5cm-pointnet2-view.png){width=28%}

*图17　八次行驶中的三维建图结果。各图截取自RViz2的三维视窗，排列顺序与图16一致。*

各次行驶的路线和观察角度不同，不能凭画面中方块的多少判断模型优劣。要比较同一场景中的识别结果，可对照后文的瓶杯静态建图。

最新板端快速路线采用320×240 RGB-D、5 cm OctoMap、0.5 Hz几何更新、0.125 Hz模型请求和2 m探索范围。下表汇总八种模型最终列示的实车结果，包含新增FDCT的地图与返航记录。

**表9　八模型实车移动建图与返航**

| 模型 | 有效发布帧 | 三核CPU均值 | OctoMap节点 | 相对本轮起点返航位移 | 实测状态 |
| -------- | ---: | ---: | ---: | ---: | --- |
| ESANet | 13 | 81.77% | 24380 | 独立雷达4.49 cm | 任务完成，共同原点航向超限 |
| EMSANet | 13 | 80.40% | 23063 | 独立雷达3.04 cm | 完整通过 |
| DFNet | 7 | 83.20% | 25855 | 独立雷达6.32 cm | 完整通过 |
| FDCT | 14 | 81.67% | 28275 | 独立雷达5.38 cm | 任务完成，共同原点位置略超限 |
| DROW3 | 23 | 80.94% | 22514 | 独立雷达5.56 cm | 完整通过 |
| DR-SPAAM | 18 | 84.99% | 27459 | 独立雷达4.99 cm | 完整通过 |
| PointNet | 14 | 82.75% | 25497 | 独立雷达3.08 cm | 任务完成，共同原点航向超限 |
| PointNet++ | 20 | 82.24% | 19910 | 独立雷达0.88 cm | 任务完成，共同原点航向超限 |

ESANet、EMSANet与FDCT均采用恢复后的固定频率调度完成两目标、返航、地图保存及正常退出，累计模型体素分别为9966、10181和13744。独立雷达本轮返航航向差分别为6.56°、$-5.23$° 和 $-1.18$°。ESANet相对共同原点的累计航向差为11.90°，超过8° 门限；FDCT相对共同原点偏移12.22 cm，略超过12 cm门限。其余五种保留各自实测版本。自动选点、路径与图像转发开销存在差异，CPU和地图节点数反映实际运行开销及结果规模。测量采用Ascend310B4 / 8T / 8 GB实车及CANN 8.0.0。同一路段采样越密，节点可能越多。评估地图时，还要对照已知墙角和门框的位置检查是否出现重影。

### 八种模型的性能差异与三维建图选型 {#case6-mobile-model-selection}

#### 推理时间为什么与地图更新速度不同

在小车上，推理只是语义建图的一道工序。相机和雷达数据需要经过CPU预处理、ACL输入输出拷贝与模型执行、CPU后处理，再完成坐标变换、体素累计和消息发布。模型输出从采集到发布的时间可表示为

$$
T_{\mathrm{total}}=T_{\mathrm{pre}}+T_{\mathrm{ACL}}+T_{\mathrm{post}}+T_{\mathrm{other}}
$$

其中 $T_{\mathrm{other}}$ 包含采集后的等待、进程间传输、桥接和发布等剩余开销。RViz2接收并渲染还需要额外时间。下表采用图17及前表对应的八次实际快速导航会话，按有效发布帧统计。主动跳帧及无效输入会降低实际更新频率。

**表10　八模型移动推理及前后处理时间**

| 模型 | CPU前处理ms | ACL含拷贝ms | CPU后处理ms | 采集至发布P95 s | 运动阶段最低可用RAM MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| ESANet | 206.05 | 512.48 | 317.49 | 2.496 | 5012.92 |
| EMSANet | 169.39 | 517.83 | 620.16 | 3.754 | 4927.00 |
| DFNet | 59.81 | 135.20 | 161.80 | 1.099 | 5301.66 |
| FDCT | 29.17 | 102.51 | 138.15 | 2.568 | 5268.28 |
| DROW3 | 180.57 | 352.91 | 65.83 | 1.188 | 5312.32 |
| DR-SPAAM | 227.16 | 580.84 | 60.98 | 2.449 | 5203.43 |
| PointNet | 136.80 | 50.33 | 20.26 | 2.152 | 5311.58 |
| PointNet++ | 1323.32 | 225.02 | 11.92 | 3.418 | 5243.75 |

前三列为均值，P95表示已发布帧采集至发布时延的第95百分位，由会话 `inference.jsonl` 中的 `age_ms` 计算。运动阶段内存余量与前表CPU同属资源采样。PointNet++ 的邻域构造仍占主要计算时间。各轮实际输入、路径及导航共享负荷有所差异，统一静态场景数据用于同任务性能对照。早期高负载及自适应调度的原始统计留在工程文档。

#### RGB-D分割模型的类别与实例建图取舍

**ESANet** 通过双编码器提取颜色与深度特征，进行多尺度融合，再由语义解码器恢复像素类别。有效深度与类别结果配对后可直接反投影为三维语义点。同类物体共享类别，因此适合室内类别地图。SUNRGB-D全量评价的8T mIoU为48.18%，ACL含拷贝延迟为182.96 ms；固定频率快速移动复测的ACL为512.48 ms、后处理为317.49 ms，13次执行全部发布。网络结构见[ESANet论文](https://arxiv.org/abs/2011.06961)。

**EMSANet** 增加实例中心、像素偏移、朝向和场景分类输出，CPU还需完成中心匹配、分组及空间统计。SUNRGB-D的mIoU为47.99%，同时取得PQ 49.79%；模型产物约130.60 MB，数据集推理均值224.41 ms。固定频率快速移动复测ACL为517.83 ms、后处理为620.16 ms，13次请求全部有效发布，累计10181个语义体素。两种模型的移动会话共享资源与实际路线有所差异。实例结果适合停车或低频关键帧观察，类别和实例投影精度仍需真实标注与相机标定共同验证。网络结构见[EMSANet论文](https://arxiv.org/abs/2207.04526)。

#### 深度补全模型的适用距离

**DFNet** 使用带跳跃连接的U-Net编码解码结构，通过密集卷积块与各尺度原始深度恢复缺失区域。8T的TransCG全量评价MAE为12.61 mm、推理均值114.75 ms。快速移动轮有效发布7帧，ACL 135.20 ms；0.3～1.0 m实测输入范围限制远处目标的补全能力。适合专门布置近距离透明或反光物体的实验，并通过外部距离量测评价补全误差。网络结构见[TransCG与DFNet论文](https://arxiv.org/abs/2202.08471)。

**FDCT** 采用OSA特征聚合、跨层捷径和像素重排解码，支持0.3～1.5 m的米制深度输入。固定频率5 cm快速移动复测的前处理、ACL和后处理均值为29.17、102.51、138.15 ms，17次请求中14次有效发布，每帧预测46549～59768个缺失像素，其余三次因实测深度范围不满足而拒绝。其静态同场景补全包含大面积背景预测，需结合透明区域真值评价。共同TransCG协议下DFNet的MAE更低，FDCT在ClearGrasp预填充协议下误差更低，适合用两种模型对照输入深度范围、预测覆盖和补全精度。

#### 两种人员检测模型的时序条件

**DROW3** 将二维扫描划分为局部距离窗口，经一维卷积回归人员候选中心和置信度。适配器重采样为1091束，在CPU构造窗口并合并候选。JRDB AP@0.5 m为82.86%，推理363.28 ms；快速移动轮ACL为352.91 ms。单帧模型适合低频人员候选显示，遮挡与相似家具轮廓可能造成误识别。网络原理见[DROW人员检测论文](https://arxiv.org/abs/1804.02463)。

**DR-SPAAM** 增加空间注意力和递归记忆，通过相邻扫描关联增强连续检测。JRDB AP@0.5 m为84.85%，推理为426.28 ms；快速移动轮ACL为580.84 ms。适配器在扫描间隔达到2.5 s时重新初始化记忆，因此低频移动调用容易失去连续时序信息。讲解时序感知宜使用约1 Hz的停车扫描设置，结合实际间隔与标注评价。网络原理见[DR-SPAAM论文](https://arxiv.org/abs/2004.14079)。

两种雷达网络均只有人员检测结果，蓝色OctoMap仍由Astra S实测深度生成。人员候选的位置和高度标记、三维几何地图与物体类别分割分别反映不同能力，应采用各自的评价指标。

从算子角度还可以解释一个容易忽略的现象。DROW3的8T OM约为3.37 MB，虽然小于ESANet的96.47 MB，但是它针对1091个局部扫描窗口执行密集卷积。8T固定输入的msProf整网迭代时间为361.09 ms，其中Conv2D任务累计202.31 ms。DR-SPAAM还显式传入和返回形状为 $1\times1091\times256\times14$ 的记忆特征，单份FP32状态约15.64 MB，因此状态处理也增加了计算与数据传输需求。衡量模型速度时需要同时关注算子工作量、中间张量及数据布局，而模型文件大小主要反映部署资产规模。

#### 点云分割模型的局部几何成本

**PointNet** 使用共享逐点网络和对称最大池化提取点块特征，预测13类室内语义。快速移动轮ACL仅50.33 ms、CPU前处理136.80 ms。单次采样4096点，局部覆盖和细粒度邻域关系受限。8T的S3DIS Area 5 mIoU为43.18%，推理为42.47 ms/块，适合快速点级语义教学。网络原理见[PointNet论文](https://arxiv.org/abs/1612.00593)。

**PointNet++** 通过分层中心采样、邻域聚合和插值传播增强局部结构表达，S3DIS Area 5 mIoU达52.88%，比PointNet高9.70个百分点。当前移植需要CPU准备四层几何索引、偏移和插值张量；快速移动轮ACL为225.02 ms、前处理为1323.32 ms，前处理约占三项合计的85%。适合停车或低频关键帧精细分割。网络原理见[PointNet++ 论文](https://arxiv.org/abs/1706.02413)。

#### 按任务启用模型的最终建议

根据八模型静态和快速移动实测，按任务选择单个网络，默认采用低负载板端5 cm OctoMap方案。

**表11　八模型教学任务及选型建议**

| 教学任务 | 首选模型 | 选型依据与运行方式 |
| --- | --- | --- |
| 移动室内类别语义地图 | **ESANet** | SUNRGB-D类别精度接近EMSANet，累计类别地图较直观，按快速路线0.125 Hz请求启动。 |
| 家具实例与空间范围展示 | **EMSANet** | 可提供实例、朝向与场景信息，优先停车或低频关键帧。 |
| 近距离透明物体深度补全 | **DFNet** | 在有效深度满足0.3～1.0 m合同时独立启用，验证预测深度误差。 |
| 透明物体深度补全对照 | **FDCT** | 0.3～1.5 m原始米制深度与缺失值协议，透明物体静态补全及实车建图通过。 |
| 低频移动人员候选显示 | **DROW3** | 单帧推理更轻，无跨帧状态间隔要求，适合低频移动对照。 |
| 连续人员检测与轨迹教学 | **DR-SPAAM** | 在连续扫描下具备时序优势，使用静止雷达约1 Hz的方案，并核查记忆状态连续性。 |
| 移动三维点级语义 | **PointNet** | ACL均值最短，适合稀疏关键点着色与点云分割入门。 |
| 静态或离线精细点云分割 | **PointNet++** | 同数据集分割精度更高，接受较大的几何预处理时间。 |

可先在停车条件下运行ESANet观察室内三维类别地图，再切换PointNet比较直接点云分割的运行特点；如果需要完整物体实例信息，增加EMSANet静态观察。人员检测选择DROW3或DR-SPAAM取决于实际扫描间隔，DFNet、FDCT与PointNet++ 可按需独立对照。由于部分单模型移动实验中CPU已接近饱和，每次启用一种网络。

## 高分辨率三维语义重建与快速实车验证 {#case6-hd-semantic-mesh}

前述八模型快速移动对照采用320×240深度和5 cm OctoMap，占据体素适合观察空间障碍。本节讲解另一种实车建图方案，采用640×480 RGB-D和2 cm Open3D TSDF在电脑端生成连续表面，并介绍从1 cm优化至2 cm的工程依据。

### 从深度像素到彩色三角网格

Open3D是处理三维数据的开源软件库，提供点云、三角网格、坐标变换和RGB-D融合等功能。在本案例中，它负责将多帧深度测量组织为表面网格；它不是SLAM定位器、语义分割模型或导航控制器。SLAM提供相机位姿，Open3D根据位姿融合几何，昇腾NPU模型补充类别或实例，RViz2最终订阅并显示这些结果。板端OctoMap的占用体素与电脑端Open3D网格服务于不同目的，不能把网格三角面数当成障碍物数或模型准确率。

程序实现位于 `ros2/rviz/mesh_fusion.py`：它接收RGB-D、相机内参和采集时刻位姿，使用 `ScalableTSDFVolume` 累计测量，提取网格后将类别和实例结果关联到顶点。电脑Docker的 `ros2/rviz/Dockerfile.mesh` 安装 `open3d-cpu==0.19.0`；这一课堂实现使用电脑CPU，不能把电脑计算时间或内存记为310B NPU资源。默认显示网格经过简化，保存的完整PLY与RViz2可见面数也不是同一指标。

水平安装的Astra S保持原位，采集640×480的配准彩色图像和毫米深度。后文早期1 cm移动对照的相机采集配置为彩色15 Hz、深度30 Hz；现行启动脚本的默认采集设置和发布步长应以实际配置与话题测量为准。激光雷达、轮式里程计与IMU继续负责定位和导航，利用相机内参与采集时刻的地图到相机变换，将不同视角的深度测量统一到地图坐标系。只融合标称测距范围0.4～2 m内的深度，完整使用每个有效深度像素。

电脑端Docker中运行Open3D的 `ScalableTSDFVolume`。截断有符号距离场（TSDF）在1 cm体素中累计表面附近的距离观测，截断距离取3 cm，多帧加权融合后通过Marching Cubes提取零距离等值面，得到包含顶点颜色的三角网格。1 cm是体素采样间隔，实际精度还受深度噪声、相机标定及定位漂移影响。水平相机看不到的物体背面、顶面和遮挡区域需要新的观察视角。当前网格可以描述连续的可见物理表面，完整闭合实体仍需要更多观测。[Open3D RGB-D融合示例](https://www.open3d.org/docs/release/tutorial/pipelines/rgbd_integration.html)

#### 区分1 cm建图与融合导航稳定性

1 cm Open3D重建已有独立实测，不应与后续融合导航的失联混为一谈。停车建图实验使用640×480 RGB-D、1 cm TSDF，电脑实际融合130帧、约2.619 Hz，得到4364个完整三角面；底盘驱动和Nav2均未启动，板卡未失联。该次相机组件退出超时，脚本执行强制清理，因此几何结果成立，但不能将收尾记为完全正常。另一次纯激光导航配合独立1 cm桌面重建的移动会话，ESANet完成两目标和自动返航，退出码为0，完整网格237945个三角面。两个实验的条件不同，均不证明之后融合导航配置已稳定。

后来测试的是同时运行激光定位、Nav2、RGB-D、ESANet和电脑网格显示的另一条融合链路。禁运动复验中，电脑已生成网格，随后开发板SSH与ICMP同时中断，属于该联合配置的稳定性失败。RGB-D数据量、打包传输及板端同步计算带来的资源压力是重点排查方向：在一组停车测试中，压缩后RGB-D数据包的平均大小由约617 kB降至约119 kB；不同轮次的场景和配置也有变化，不能仅凭这一对照断言失联由数据量单独造成。串口内核日志、供电和有线网络对照仍需补充。该问题不推翻前述独立1 cm建图结果，也不应把独立建图的成功等同于融合导航已通过长期稳定性验收。

语义融合借鉴 [SemanticNDT](https://github.com/TUI-NICR/semantic-mapping) 的跨帧类别统计与 [PanopticNDT](https://github.com/TUI-NICR/panoptic-mapping) 的实例关联方法。ESANet的语义像素通过对应深度投影至三维空间，在语义体素内跨帧投票，再将类别赋予邻近网格顶点。EMSANet进一步根据可见三维体素交并比及匈牙利匹配关联跨帧实例。这里复用Open3D的TSDF几何算法，采用适合教学的语义与实例关联实现。

板端只负责传感器、导航、NPU推理及RGB-D数据打包。初始实测采用3 Hz几何采集目标、0.25 Hz语义请求和6 s网格刷新间隔；经后续资源审查，快速课堂模式默认调整为0.75 Hz几何请求、0.125 Hz模型请求和3 s网格刷新间隔。RGB纹理采用JPEG（质量90），16位深度使用无损zlib压缩，模型输入保持原始数据。电脑端简化到至多16000个显示三角面，同时保存完整PLY。在模型预览窗口中显示实时类别，模型结果过期时使用最新RGB。这样可独立观察几何更新与语义更新。后续静态复验获得网格，但联合RGB-D、ESANet和RViz2的另一轮禁电复验发生失联，长期稳定性尚未通过。

停车场景中，一轮使用JPEG彩色与无损深度并关闭独立RGB预览的ESANet测试，平均数据包由另一轮的约617 kB变为119 kB，实际融合率由0.738 Hz变为2.516 Hz，板端整机CPU均值由69.97% 变为58.97%。多项配置和观测条件发生变化，这些差异不能全部归因于压缩。进一步将EMSANet的TSDF体素从1.5 cm缩小到1 cm，固定位置网格三角面由1586增至4364，实际融合率由2.578 Hz增至2.619 Hz，整机CPU均值由62.75% 变为62.06%。主平面拟合内点RMS分别为1.94 mm和2.18 mm，说明表面自身的平面一致性接近。由于缺少外部三维真值，不能由这个数值获得绝对尺寸误差。

### 快速移动采集与自动返航

以下命令用于复现高分辨率连续网格实验。早期联合运行曾发生整板失联，后续供电线对照及板端低负载快速路线验证见本节末尾。高分辨率移动前仍应完成受监护的禁运动检查。

先做停车验证。在电脑WSL的案例目录构建网格镜像，然后将 `user@board` 替换为当前板卡SSH地址启动静态RViz2：

```bash
docker build -f ros2/rviz/Dockerfile.mesh -t smart-car:humble-mesh ros2/rviz
```

```bash
CASE6_MESH_RESOLUTION=.01 CASE6_MESH_DEPTH_STRIDE=1 \
CASE6_MESH_UPDATE_SECONDS=6 CASE6_MESH_MIN_DEPTH_MM=400 \
CASE6_MESH_MAX_DEPTH_MM=2000 \
bash ros2/rviz/run_live.sh --semantic-static --mesh --profile auto user@board
```

板端运行以下命令，依次观察两个模型各60 s的静态感知。

```bash
CASE6_STATIC_DEPTH_WIDTH=640 CASE6_STATIC_MESH_ONLY=1 \
CASE6_STATIC_SURFACE_HZ=3 CASE6_STATIC_RGBD_HZ=.25 \
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  "docs/evidence/lesson-mesh-static-$(date +%s)" 60 esanet emsanet
```

停车验证完成后，关闭静态显示。电脑端用快速演示预设启动移动显示，沿用上述1 cm体素与深度范围，每次自动创建独立输出目录。

```bash
CASE6_MESH_RESOLUTION=.01 bash ros2/rviz/run_live.sh --quick-2m --profile esanet user@board
```

在板端案例目录采集独立雷达参考，实验目录必须是新目录。小车车头朝向客厅，身后有可拟合的直墙。

```bash
demo=ros2/src/ascend_r550_navigation/semantic_mobile_compare.sh
r="docs/evidence/lesson-mesh-mobile-$(date +%s)"
bash "$demo" --capture-origin "$r"
```

教师现场确认充电线已断开、路线畅通且能立即切断驱动后，再单独执行移动命令。

```bash
bash "$demo" --quick-2m --supervised "$r" esanet
```

在另一个板端终端进入相同案例目录并激活环境，运行以下命令提前结束观测并请求返航。使用 `--stop` 会终止任务和驱动，紧急情况下直接切断驱动。提前返航仍需要有效定位和可通行路径。

```bash
python -B ros2/src/ascend_r550_navigation/native_room.py --return-home
```

小车基于独立雷达拟合后墙，限制探索在墙前3 m与起点半径2 m的交集内，左右沿实际自由空间行驶，避开后墙外走廊。程序完成初始转向采集与两个预选观测目标后自动返航。结束后核对零速度、任务状态与独立雷达返航误差。若原点误差超过12 cm或航向误差超过8°，程序暂停下一轮，现场复位和对齐后才能继续。停止旧RViz2会话，使用新输出目录与 `--profile emsanet` 启动界面，保持其余参数一致，再把板端命令末尾的 `esanet` 改为 `emsanet`，使用同一个参考目录。两轮模型各自累计网格。

### 连续网格的显示开销

早期640×480、1 cm TSDF实车试验验证了类别与实例网格的生成，也发现板端CPU接近饱和时会有感知结果过期。电脑端TSDF积分单帧约8 ms，显示还受到传输、网格提取和简化影响。连续表面面数主要随路径、可见表面及观测密度变化，几何真值需要独立测量。课堂快速路线采用前文八模型板端占据建图方案，静态网格观察使用后文双瓶对照。比较两幅网格时，固定视角并选择同一截面，观察两瓶之间的间隙是否仍然可见。

## 同一场景八模型静态对照与动态表面清理 {#case6-dynamic-seven-models}

### 用新的深度观测清理动态表面

当人员走过相机前方时，原始RGB-D数据包含人员表面。累计TSDF会融合这些几何测量，人员离开后可能保留历史表面。此前现场测试人员走过后，第一次自由空间过滤已剔除10707个网格顶点，RViz2仍存在明显残影。原因之一是Astra S当前使用的0.4～2 m有效深度范围可能无法观测人员背后的背景，缺少可以证实旧表面已消失的新测量。

本案例借鉴DynaSLAM的动态语义掩码、ReFusion的深度残差检测以及Panoptic Multi-TSDF的地图变化维护思路，在电脑端增加轻量级公共模块 `dynamic_surface.py`。三种方法的原理可分别参考 [DynaSLAM](https://github.com/BertaBescos/DynaSLAM)、[ReFusion](https://github.com/PRBonn/refusion) 和 [Panoptic Mapping](https://github.com/ethz-asl/panoptic_mapping)。

- ESANet、EMSANet复用现有的人员类别预测，传输对应三维采样点，过滤显示及导出网格中的人员表面，同时排除人员类别参与常规语义投票。
- 将历史网格顶点投影到近期相机视角，比较顶点深度与原始实测深度。最近三帧中至少两帧的实测距离比顶点深度大5 cm，且最近一次有效证据为空闲时，记录自由空间并清理对应历史表面。缺失深度一般保持未知；仅对已确认清理区域附近、满足近场条件的缺测碎片执行有限扩展。八种模型共享实测几何入口。
- 停车模式保留最近8个RGB-D关键帧。固定相机像素在最新三帧中至少两次有效测量接近时，获得当前背景深度。每次刷新重新融合近期一致的像素，避免短时前景在静止场景持续积累。移动模式仍使用全局累计TSDF，并依据有效观测清理显示与导出表面，内部TSDF的体素直接清除尚未完成。

![动态表面检测与网格更新流程](./img6/dynamic-surface-flow.png){width=143mm .text-flow .case6-textbook-figure}

*图18　深度变化检测与模型候选共同更新三维表面。*

学生可以在小车停车、底盘驱动关闭时重复观察一个可移动物体。先记录背景，然后在相机前放置物体，待网格稳定后将其移出画面。实车采用EMSANet进行圆凳移除试验，采用FDCT进行水杯移除试验，透明瓶在后一轮保持原位。两轮均比较放置前、物体在场及移除后的真实网格顶点。

**表12　两种模型的真实物体移除验证**

| 模型 | 移除物体 | 前景候选顶点 | 移除后残留顶点 | 背景恢复率 |
| --- | --- | ---: | ---: | ---: |
| EMSANet | 圆凳 | 808 | 0 | 4012/4574（87.71%） |
| FDCT | 不透明水杯 | 12 | 0 | 559/572（97.73%） |

![水杯放入前、在场和移走后的相机画面与三维网格](img6/r550-vessel-stages-book.png){width=143mm .screen-wide}

*图19　水杯移走前后的场景变化。上排为相机画面，下排为同一阶段的三维网格。先看左侧水杯出现和消失的位置，再看右侧始终未动的透明瓶。*

下排的黄色方块是模型补出的深度，水杯移走后，透明瓶附近仍有黄色方块。判断水杯是否已从地图中消失，要检查水杯所在区域的实测网格。对照表12，该区域的前景候选顶点从12个降至0个。再与放杯前的背景比较，原有的572个背景顶点中，有559个能在移除后的网格中找到距离不超过3 cm的匹配点。

EMSANet圆凳试验采用1 cm网格，FDCT水杯试验采用2 cm网格，并在指定水杯区域统计前景候选顶点。FDCT从获取水杯消失的深度观测至网格确认清除的采样时延约4.63 s。两种场景的物体尺寸、采样范围、有效深度和网格分辨率有差异，背景恢复率用于观察各自的几何更新效果。

动态几何处理主要在电脑端完成。EMSANet移物试验中板端CPU仅增加约0.8个百分点。八种模型配置均通过相同实测深度及合成序列回放，前景候选顶点分别由353个和356个清除至0。可依次查看物体放入前、放入后和移走后的同一片区域，同时检查静态背景有无被误删。

### 相同瓶杯场景的八种模型实测图 {#case6-static-eight-models}

在小车充电停车状态，将透明瓶与不透明水杯固定摆放在水平Astra S前。采用640×480 RGB-D、1 cm TSDF和3 Hz几何请求，每种模型在首次有效输出后测量30 s。RGB-D与点云模型请求0.25 Hz，雷达模型请求1 Hz，每轮独立初始化显示地图。共同RGB图保留瓶杯区域，八幅三维图保留相同视角的实际渲染区域。观察时先找两只瓶子和杯子的轮廓，再检查桌面是否连续。更新频率不同，不能用截图张数比较几何质量。

![共同瓶杯场景RGB原图与八模型静态三维建图结果](./img6/r550-static-vessel-eight-book.png){width=100%}

*图20　相同瓶杯场景的RGB图与八种模型640×480、1 cm TSDF静态三维建图对照。左上为实际相机图像；ESANet、EMSANet展示类别及实例感知，DFNet、FDCT展示深度补全，DROW3、DR-SPAAM展示雷达人员候选与实测几何，PointNet、PointNet++ 展示点云类别。FDCT的黄色区域为预测补全层，DFNet本场景无符合条件的预测像素。*

### 推理、资源与建图规模的联合评价

**表13　八模型同场景静态感知的推理与资源开销**

| 模型 | 有效发布 | 前处理ms | ACL ms | 后处理ms | 板端全核CPU均值 | 最低可用内存MiB |
| -------- | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 7/7 | 70.14 | 275.37 | 486.09 | 39.34% | 5101.86 |
| EMSANet | 7/7 | 52.05 | 276.62 | 606.64 | 38.29% | 5036.11 |
| DFNet | 7/7 | 19.18 | 118.17 | 119.48 | 35.35% | 5358.79 |
| FDCT | 7/7 | 10.67 | 87.36 | 125.59 | 35.73% | 5366.99 |
| DROW3 | 29/29 | 80.26 | 363.48 | 18.97 | 42.38% | 5366.63 |
| DR-SPAAM | 29/29 | 62.82 | 465.58 | 17.09 | 39.56% | 5275.43 |
| PointNet | 7/7 | 147.97 | 44.07 | 13.17 | 34.51% | 5370.57 |
| PointNet++ | 7/7 | 711.13 | 170.73 | 12.64 | 40.51% | 5313.04 |

八种模型的100次推理均有效发布，各RGB-D与点云模型更新约0.245～0.248 Hz，两种雷达模型约0.94 Hz。真实几何网格融合频率为2.451～2.511 Hz，完整网格包含3744～3827个三角面。瓶杯场景中DFNet的预测像素为零，FDCT每帧平均预测217318个缺失像素，RViz2以黄色单独展示最多4096个预测点。FDCT较宽输入范围和不同网络输出也会补全大面积未知背景，实际补全准确性需依据独立真值验证。雷达候选和点云类别也需真实标注评价。八种模型共享实测RGB-D几何链路。

瓶杯静态场景中EMSANet的ACL略高于ESANet，FDCT比DFNet低约26%，DR-SPAAM比DROW3高约28%，PointNet++ 的CPU前处理约为PointNet的4.8倍。结合[八模型选型建议](#case6-mobile-model-selection)，课堂按任务选择单模型。若处理时间主要花在点云准备上，即使缩短ACL执行时间，整帧耗时也可能变化很小。

### 发布候选的实车回归与网格刷新开销

完成上述停车测量后，以优化代码重新进行ESANet的两米移动建图。新驱动通过板端9项测试及禁运动联调。首次启动在零速握手阶段退出，随后补充新零速消息确认。第一次实际移动因定位超过2 s未更新而停止，重新对齐原点后将几何请求由3 Hz降到2 Hz、语义请求由0.25 Hz降到0.125 Hz，并限制快速初始转向角。最终会话完成两个观测点并自动返航，退出码0，独立雷达测得距当轮起点8.95 cm、航向差1.89°，距共同原点9.75 cm、航向差2.11°。

本轮实际轨迹5.36 m、最大径向距离1.55 m，位姿记录时长约170 s。板端发布241个几何帧，电脑融合207帧，实际融合率1.304 Hz，平均单帧积分8.70 ms。19次NPU推理均有效发布，ACL均值1138.7 ms，语义更新率约0.123 Hz。导航阶段三可用核CPU均值约99.97%，最低可用RAM 4794 MiB，电脑容器CPU均值约176%，内存均值664 MiB。地图清理后保留237945个三角面，末次过滤4080个顶点。移动场景存在物体变化时的清除准确率仍需专项验证。

当完整地图逐渐增大时，即使单帧TSDF积分快速，提取完整网格、动态表面过滤、语义投票映射、网格简化与PLY保存也会增加刷新耗时。这轮电脑最后一次网格处理用时4.454 s，而RViz2只显示约16000个三角面。程序完成上一次网格处理后才等待下一次6 s刷新间隔，地图较大时两次显示更新可能相隔约10 s。相机采集频率、TSDF积分频率和三维显示刷新频率应分别测量。

为选择适合相机和教学的体素尺寸，返航后保持相机静止，采集24帧实际640×480 RGB-D数据。14939个连续有效像素的深度时间标准差中位数为1.66 mm，第95百分位为4.43 mm。该测量反映当前场景深度重复性，绝对测距误差仍需外部参考。随后采用同一序列的最近八帧及一致性过滤，分别构建四种体素分辨率的网格。

**表14　同一深度序列的体素尺寸与网格开销**

| 体素边长 | 完整三角面 | 八帧积分耗时ms | 提取与准备耗时ms |
| --- | ---: | ---: | ---: |
| 1 cm | 2842 | 46.57 | 3.05 |
| 1.5 cm | 1029 | 35.22 | 1.38 |
| 2 cm | 470 | 36.17 | 1.17 |
| 3 cm | 162 | 30.50 | 0.34 |

2 cm体素的三角面数量比1 cm减少83.5%，3 cm在这一有限视角下进一步减少至162面，细长部件可能难以表示。本案例将快速课堂界面 `--quick-2m` 默认调整为2 cm，继续保留完整像素步长和640×480深度采集。如果需要重现本节1 cm实测，可设置 `CASE6_MESH_RESOLUTION=.01`。同输入的静止测量适合观察体素尺度与表面覆盖的关系。

2 cm移动复测进一步验证了实际运行开销。ESANet累计融合267帧，完整网格46452个三角面，实际融合1.459 Hz，末次处理耗时0.625 s；一个观测目标超时，自动返航偏移12.60 cm。EMSANet首轮触发位姿更新超时保护。将几何请求由2 Hz降至1 Hz后，EMSANet完成两个观测点并自动返航，实际融合0.785 Hz，完整网格47145个三角面，末次处理耗时0.797 s，返航偏移11.95 cm。DFNet在相同1 Hz设置下完成两个观测点并返航，实际融合0.869 Hz，完整网格42584个三角面，返航偏移14.49 cm，超过本案例 12 cm对照门限，程序暂停等待复位。由于采集频率、路径和有效深度各有差异，这些移动结果适合分析实时性和导航稳定性，不宜以三角面数直接排序几何精度。移动中的板端定位与导航资源竞争仍需监测。

### 640×480、2 cm TSDF移动三维重建实测 {#case6-mobile-tsdf-2cm}

本实验保留高分辨率相机采集，电脑按照2 cm TSDF融合连续表面，2米探索半径内完成观测与返航。采用 `--quick-2m` 快速预设，默认几何请求0.75 Hz、模型推理请求0.125 Hz。电脑端按模型切换RViz2界面。

```bash
CASE6_MESH_RESOLUTION=.02 bash ros2/rviz/run_live.sh --quick-2m --profile pointnet user@board
```

板端通过此前采集的共同原点目录启动对应模型。更换模型时，两端使用相同模型名称。

```bash
CASE6_MOBILE_DESKTOP_MESH_HZ=.75 CASE6_MOBILE_SEMANTIC_HZ=.125 \
bash "$demo" --quick-2m --supervised "$r" pointnet
```

八种模型均已获得640×480、2 cm TSDF实车移动网格。为保留实际运行条件，下表列出几何请求频率和实测融合频率。各轮采用2 m快速路线和0.125 Hz模型请求。ESANet有一个观测点超时，其余模型的最终列示轮次完成两个观测点并返航。

**表15　八模型2 cm TSDF实车移动建图性能**

| 模型 | 几何请求/实际融合Hz | 完整三角面 | ACL均值ms | 发布/请求 | 板端分配核全会话CPU % | 返航偏移cm |
| -------- | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 2/1.459 | 46452 | 1074.88 | 20/22 | 94.20 | 12.60 |
| EMSANet | 1/0.785 | 47145 | 1338.91 | 6/12 | 91.67 | 11.95 |
| DFNet | 1/0.869 | 42584 | 150.89 | 5/20 | 93.85 | 14.49 |
| FDCT | 0.75/0.648 | 25019 | 99.34 | 11/16 | 82.68 | 5.73 |
| DROW3 | 0.75/0.662 | 59832 | 379.12 | 11/11 | 94.80 | 9.91 |
| DR-SPAAM | 0.75/0.641 | 71297 | 843.64 | 24/24 | 95.27 | 11.99 |
| PointNet | 0.75/0.669 | 39723 | 53.63 | 17/17 | 92.90 | 7.61 |
| PointNet++ | 0.75/0.696 | 55234 | 283.86 | 3/12 | 92.52 | 6.14 |

图21和图22取自表15各次行驶的RViz2三维视图，均采用640×480图像和2 cm的TSDF体素。先沿青色轨迹观察小车经过的区域，再比较各模型在已观测表面上给出的结果。没有着色的区域仍可能包含实测几何。

![ESANet、EMSANet、DFNet和FDCT的移动三维地图](./img6/r550-mobile-eight-tsdf-rgbd.png){width=140mm .text-flow .screen-wide}

*图21　语义分割与深度补全模型的移动建图结果。上排为ESANet和EMSANet，下排为DFNet和FDCT。FDCT的末次地图未保留预测层。*

![DROW3、DR-SPAAM、PointNet和PointNet++ 的移动三维地图](./img6/r550-mobile-eight-tsdf-lidar-pointcloud.png){width=140mm .text-flow .screen-wide}

*图22　激光雷达与点云模型的移动建图结果。DROW3的黄色区域表示与人员候选关联的表面。DR-SPAAM的末次地图未保留人员候选层，PointNet++ 的末次地图没有关联语义顶点。*

表15的CPU占用按全会话平均，包含启动、观测、返航和清理。ACL耗时按实际执行的推理尝试取平均。FDCT的一部分输入因实测深度超出0.3～1.5 m的范围而未发布。不同模型的几何采集频率、实际路径和可见表面存在差异，网格规模反映观测覆盖与融合状态。比较模型性能及任务质量时，应使用统一的静态场景或公开数据集。例如，两次行驶看到的瓶身背面面积不同，顶点数的差异就可能来自观察角度。

### 动态表面清除与多传感器融合导航

累计三维网格需要及时处理移动物体。实车停车验证中，放置物体产生了353个近场前景候选顶点，移走后累计网格仍有128个候选点残留。残留集中于低处的深度缺失区域。程序使用最近三帧中的两次有效自由空间证据、原始深度像素和有时限的人体语义关联。对距已确认清理表面15 cm内、位于相机前1.5 m且持续缺失深度的无占用证据碎片，进一步执行局部网格清理。已清理表面的类别与实例投票同步删除，实测占用可恢复对应表面。

保存的五帧真实移除后深度回放中，仅使用直接自由空间证据时剩余193个候选点，启用补充规则后剩余0个。最新八种模型配置的共同几何回放均将实测序列中的353个和合成序列中的356个前景候选顶点清理至0。该结果验证公共清理算法，移动场景实时清理延迟仍需独立实测。

融合导航采用激光雷达与RGB-D实测障碍观测，沿用轮编码器与IMU的EKF、激光SLAM、Nav2路径规划、碰撞监控和自动返航。可选的电脑端连续网格使用2 cm TSDF。神经网络对满足近距离条件且年龄不超过3 s的人员观测提供额外限速输入。ESANet与EMSANet使用有实测深度的人体语义点，DROW3与DR-SPAAM使用激光人员候选，DFNet、FDCT、PointNet和PointNet++ 提供对应建图感知结果。

![多传感器融合导航与人员观测限速](./img6/fusion-navigation-flow.png){width=138mm .text-flow .case6-textbook-figure}

*图23　激光、里程计、深度观测与人员候选共同参与导航。*

![多传感器观测与电脑端语义网格](./img6/fusion-mesh-flow.png){width=87.7mm .text-flow .case6-textbook-figure}

*图24　深度、模型结果和位姿共同更新电脑端动态语义网格。*

禁电融合连接验证确认，新鲜人员观察可以触发附加限速，超过新鲜度门限的预测会被丢弃并释放附加限速，底盘始终保持零速。后续实际移动采用前文八模型低负载板端快速路线，连续网格配置的长期移动稳定性仍待进一步验证。

FDCT充电停车状态的640×480、2 cm TSDF禁电融合复测取得496个新鲜非空深度帧，5次模型推理全部有效发布，ACL平均延迟为99.710 ms，桌面融合率为0.715 Hz，完整网格1021个三角面。Nav2规划后正常取消目标，底盘发送速度和实测里程计速度始终为零，检查退出码为0。该结果完成FDCT高分辨率静态融合连接验证。2 cm TSDF移动重建及返航须独立开展。

历史640×480融合静态导航连通性试验及其资源数据、图片均保留在工程文档。八种模型在同一双瓶场景的静态对照见[统一静态感知](#case6-static-eight-models)，动态清理的回放数据按实际参与验证的模型配置记录。

### 板端模型最终实测与故障排查

板端演示统一采用320×240 RGB-D、5 cm OctoMap、0.5 Hz几何更新、0.125 Hz模型请求与2 m快速路线。几何障碍观测仍来自激光雷达和实测深度。神经网络提供类别、实例、深度补全或人员候选，点云几何与语义信息按各模型的任务契约结合。

EMSANet并发融合导航时曾发生整板重启。独立实景输出检查共31帧，五个输出张量形状、有限数值、类别索引和实例几何均符合检查条件，推理进程RSS从约677 MiB升至约683 MiB后趋于稳定。完整融合导航禁用神经网络的实车对照顺利完成两处观测及自动返航，独立雷达测得返航偏移2.02 cm。排查期间曾采用CPU 80% 暂停、70% 以下恢复的推理调度。供电链路故障得到独立复测证据后，为进一步统一各模型测试条件，恢复按配置频率请求及原有RGB-D缓存，保留单模型结果队列容量为1、忙时使用最新观测及过期处理。导航运行期间CPU和内存由已有资源采样器统一记录，移除周期性NPU管理命令调用。ESANet、EMSANet和FDCT的5 cm固定频率复测均完成两目标、返航并正常退出，FDCT的2 cm复测也完成任务。表9、表10及图16、图17采用三种模型的最新复测会话和其余五种模型的实测会话。各轮共同原点验收状态见表9，早期自适应调度与退出异常记录保存在工程文档。

保持相同软件和导航参数，使用安克充电宝独立为香橙派供电。用户将原绿联PD60供电线更换为绿联PD100供电线后，完成实车任务；换回原PD60线后在返航起始阶段再次失联；重新使用PD100后完成地图保存和正常退出。这三轮对照表明原供电线或供电链路与故障具有明显相关性，具体瞬时电压、电流和PD协商情况尚未测量。PD100首次返航位置误差3.53 cm、航向差 $-6.43$°；第二次返航位置误差5.92 cm、航向差24.82°，后者超出8° 对照门限。日志显示SLAM在第二次返航过程中产生约 $-21.6$° 的地图与里程计航向修正，因此将实体车头对齐改为使用轮速与IMU融合的连续里程计坐标系初始航向，并以独立雷达进行最终复核。修正后使用PD100完成两目标、返航和地图保存，独立雷达测得本轮返航偏移8.03 cm、航向差 $-4.87$°，相对共同原点偏移6.76 cm、航向差 $-2.65$°，均通过门限。板卡重启时，开机停车服务发送零速度并核对串口反馈，实车过程仍需现场独立急停。

八种模型的最终实车数据见前文[移动三维建图与八种模型对照](#case6-mobile-3d)。几何和识别精度应结合[同场景静态对照](#case6-static-eight-models)及公开数据集的测量进行评价。

使用另一台充电宝及同一PD100供电线再次运行EMSANet，板卡全程稳定，完成建图、正常退出并保存25749个OctoMap节点和7803个语义体素。相对起点的独立雷达返航位移7.18 cm、航向差6.84°。共同原点累计位置偏移14.18 cm超出12 cm门限，批次自动暂停。充电宝品牌型号待补充。

## 实验总结与迁移练习 {#src-experiment-case6-h34}

完成本案例后，按阶段提交实验记录。

1. ROS 2通信。列出节点与话题，说明激光扫描、里程计、地图和TF的关系，在RViz2中检查数据与坐标一致性。
2. 几何建图。比较5 cm与2.5 cm占据体素的地图细节、点云频率和计算负荷，再观察1 cm TSDF的连续表面，解释未知区域、真实物体尺寸与定位误差的关系。
3. 自主导航。在教师监护下记录一轮探索与返航的任务状态，说明地图坐标残差与独立定位误差的区别。
4. NPU语义感知。结合公开数据集对照图和实车静态图，选择一个RGB-D分割模型和一个人员检测模型，解释网络结构、精度、三维效果、端到端延迟与资源的取舍。使用同一传感器点块比较PointNet和PointNet++ 的前处理比例，观察类别、实例及人员候选，记录错误类别、遮挡及实际更新频率。对比ESANet和EMSANet的几何刷新与语义刷新频率，解释过期丢弃对有效发布率的影响。
5. 动态建图。停车时完成物体放置前、在场和移除后的三次地图保存，统计3 cm近邻范围内的残留顶点和原背景保留比例，解释无有效深度、遮挡以及语义误判对清除结果的影响。

可用ChatGPT或DSH辅助阅读对应模块和解释日志。例如，请工具在案例目录内梳理深度图、`CameraInfo`、点云与地图的处理链，列出实际运行的话题及验证命令，再根据自己的实验输出判断哪个环节出现瓶颈。所有结论应以本次采集的实测记录为依据。
