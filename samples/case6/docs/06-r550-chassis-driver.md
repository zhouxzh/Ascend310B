# R550 差速底盘与自研驱动

本页面向从零复现案例 6 的 R550 差速小车，覆盖硬件接口、8T 上的 ROS 2 Humble 构建、自研驱动的协议与服务、安全状态机、标定摘要和故障对照。上层选点、Nav2 参数、地图结果和覆盖边界属于[原生导航与自动探索](07-r550-native-navigation.md)和[纯激光雷达房间建图实测](08-r550-pure-lidar-mapping.md)，本文不重复。

当前有人监护的正式链路是 `native_room.py`：Nav2 与行为树 → 速度平滑 → 碰撞监控 → `/room/safe_cmd_vel` → 自研驱动 → STM32。视觉感知、Gradio 页面和 NPU 推理不在这条速度链上。本文的运动结论只来自 8T；20T 未验证。

本轮 最后部署的融合导航配置将速度范围调整为前进 0.10 m/s、倒车 0.08 m/s、转向上限 0.40 rad/s，规划最小半径 0.25 m。驱动 CTest 7/7 通过；新组合实车尚未验收，较早的 0.09 rad/s 和 0.05 m/s 配置记录仅对应历史会话。最新边界和接手步骤见[融合自主探索、三维建图与返航](13-r550-fused-navigation-handoff.md)。

> **旧配置记录，当前以[原生导航](07-r550-native-navigation.md)和[纯激光雷达建图实测](08-r550-pure-lidar-mapping.md)为准。** 早期试验曾把倒车和原地旋转一并禁用，沿用 42 cm 转向门槛，并在导航中启用全向 `BodyStop` 停车区。现在只有原地旋转继续禁用；倒车弧线和 `BackUp` 已纳入当前导航，碰撞保护只保留方向性 `FootprintApproach`。旧记录中的 0.50 m/s、0.50 rad/s 悬空指标也不是当前导航设定值。

## 硬件接口与供电

| 对象 | 当前配置 | 核对要点 |
| --- | --- | --- |
| 主控 | Orange Pi AIpro 8T，Ascend310B4 / 8T，Ubuntu 22.04 arm64，ROS 2 Humble 系统 Python 3.10 | 8T 单独留证；20T 的板况、串口和标定另测 |
| 车型 | 轮趣 R550，底盘模式 `Diff`，ROS 车型 `mini_diff` | OLED 首行应为 `Diff`；单看产品名不能确认车型 |
| 底盘串口 | `/dev/wheeltec_controller`，USB 序列号 `0002`，WCH 设备，115200、8N1、无流控 | 当前代码同时核对 serial、控制器 by-id 和雷达别名不重复 |
| 激光雷达 | `/dev/wheeltec_lidar`，USB 序列号 `0001`，M10P，配置 `ls_M10P_uart` | 与底盘是两个独立设备；不要固化 `ttyACM0/1` |
| IMU | 与底盘状态帧共用 STM32 串口，驱动发布 `/imu/data_raw`，坐标系 `gyro_link` | 不是独立 IMU 设备；无有效绝对姿态 |
| 深度相机 | 奥比中光 Orbbec Astra S，USB `2bc5:0402`，产品字符串 `ASTRA S`，结构光 RGB-D | 当前未启用、未取流；不是 UVC 摄像头。型号依据、标称规格和接口见[深度相机记录](05-r550-astra-s-rgbd-camera.md) |
| 供电 | 随货手册要求电池电压大于 10 V；当前驱动和导航保护窗为 10.8 V < V < 12.7 V | 欠压或过压会撤销使能；不得为通过检查而放宽门限 |

两个设备别名由 udev 按 USB 身份生成。当前驱动的物理控制入口强制要求底盘路径解析到 `/dev/wheeltec_controller`，且 serial 为 `0002`；`native_room.py` 还会核对底盘 `0002`、雷达 `0001`，并在启动前检查两者都没有被其他进程占用。

```bash
ls -l /dev/serial/by-id/ /dev/wheeltec_controller /dev/wheeltec_lidar
readlink -f /dev/wheeltec_controller /dev/wheeltec_lidar
udevadm info --query=property --name=/dev/wheeltec_controller
udevadm info --query=property --name=/dev/wheeltec_lidar
fuser -v /dev/wheeltec_controller /dev/wheeltec_lidar
```

断开电机使能或让驱动轮离地后逐个核对。重插后别名和序列号应保持不变；只依赖 `ttyACM*` 枚举顺序不可复现。

上电前检查使能开关、接线和现场净空。上电后保持车体静止约 10 秒，等待 STM32 初始化完成；确认 OLED 显示 `Diff`、控制源为 `ROS`。手机 APP 摇杆会把控制权切到 `APP`，正式测试必须退出 APP。蓝牙 `WHEELTEC-IOS` 的 FFE1 通知只作约 5 Hz 的只读观察，正常导航不依赖蓝牙；APP 与 ROS 不得同时发令。

供电异常要单独排查。驱动和标定入口在电压不满足窗口时拒绝使能，运动过程中跌出门限会主动发零并撤销使能；电量接近 10.8 V 时不要继续叠加转向、雷达和地图负载。充电和电池检查使用配套充电器；仅凭指示灯不能判断电池已接通或电量充足。

## ROS 2 环境与构建

8T 的安装基线是 Ubuntu 22.04.3、arm64、内核 5.10、ROS 2 Humble 二进制包和系统 Python 3.10.12。案例运行环境另有 `ascend` conda、Python 3.9.25 和 CANN；ROS 驱动、EKF、SLAM Toolbox、Nav2 使用系统 Python 和 `/opt/ros/humble`，不能把 ROS 包装入 conda，也不要在运行 ROS 节点的子进程里先加载 CANN 库。

Humble 基础包和导航/建图依赖需按官方签名源安装。8T 当前环境使用清华 ROS 2 镜像和 Open Robotics 公钥；若公钥轮换，应按官方说明更新，不能关闭 TLS 或签名校验。除 `ros-humble-ros-base`、`ros-dev-tools`，当前导航至少需要 `ros-humble-navigation2`、`ros-humble-nav2-bringup`、`ros-humble-slam-toolbox`、`ros-humble-robot-localization`、`ros-humble-ackermann-msgs`、PCL、OpenCV 和 `python3` 图像依赖；具体包以当前 `package.xml` 和 `rosdep check` 为准。安装前用 `apt-get -s` 审查，遇到替换 CANN、驱动、内核、系统 Python 或锁定包的提议应停止。

M10P 驱动和串口库不包含在自研驱动包内。当前 `native_room.py` 固定从轮趣 Atlas 工作空间加载雷达驱动：

```text
~/Documents/Ascend310/workspaces/case6/r550-atlas/install/lslidar_driver
```

更换开发板并将雷达移至顶层后，导航入口改用案例自身的 [M10P 顶层雷达配置](../ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml)。配置通过 USB 序列号 `0001` 的稳定设备路径连接雷达，发布完整 360° 的 `/scan`，测距范围仍为原厂 ROS 配置的 0.15～50 m，不启用车体角度掩码和额外点云坐标预处理。安装外参由 TF 单独提供。

新 8T 开发板（无线 MAC `网卡-02`）两次各 12 秒的 M10P 原始串口采集均收到约 144 圈扫描。移至顶层后，正后方 180°～190° 的有效回波比例 99.4%，中位距离 0.299 m，最短有效距离 0.243 m。后方数据未出现连续角域的大面积缺失。原始报文读取期间未向雷达或底盘发送任何运动控制指令。现场测量确认新扫描面离地 220 mm，旋转中心仍在轮轴前方 121 mm，左右居中且朝向不变。当前静态 TF 更新为 `(0.121, 0, 0.220)` m，RPY 全零；RViz 模型同步抬高雷达 70 mm。此板尚未编译 Atlas 雷达节点，顶层 YAML 已同步并核对哈希，ROS 2 `/scan` 发布待部署雷达驱动后验收。

在新板独立 ROS 域中启动静态 TF 进行验证，`tf2_echo base_footprint laser` 实测平移为 `[0.121, 0.000, 0.220]`，旋转四元数为 `[0.000, 0.000, 0.000, 1.000]`。验证后退出测试 TF 进程，底盘未启动。

后续复扫再次得到 3455 个有效 M10P 报文、144 圈数据，未发现任何非零且小于 150 mm 的原始距离值。正后方 180°～190° 的有效回波比例为 99.6%，中位距离 0.299 m，最短有效距离 0.244 m。0.15 m 仍为原厂 ROS 驱动的最小有效测距配置，原始串口检查独立于此过滤。

新板原生 APT 安装 PCL 和雷达依赖的模拟结果会升级 33 个已有系统包并新增 311 个包。为隔离这些依赖，准备了 [雷达独立构建目录](../ros2/lidar_driver/)，采用 Linux ARM64 的 `ros:humble-ros-base` 容器并使用板端 host 网络加入 DDS 域 78。板端已收到原轮趣 Atlas 源码子集 `lslidar_driver` 5.1.1 和 `lslidar_msgs`（归档 SHA-256 `e1fbcf8d855706afff9f95606028d7274877107c894f72b81eb9f21dd0fe2a65`），保存于 `ros2/lidar_ws/src/`。板端拉取 Docker Hub 超时后，在电脑下载相同的 ARM64 ROS 镜像并离线同步，镜像归档 SHA-256 `09684fed0118d59148948ef2a09622342d5e8392dda206a9a68b33a2e6a28a72` 已在板端验证通过。导入镜像期间 SSH 与 ICMP 连接中断，局域网未重新发现该板 MAC，串口也未连接；雷达编译与 ROS 2 `/scan` 尚未验收。联合 [RViz2 配置](../ros2/rviz/combined.rviz) 已准备，精确叠加雷达和深度点云仍需确认相机安装外参。

重新开机后，镜像导入成功，PCL 依赖在独立容器内安装完成，`lslidar_msgs` 编译成功。在原厂 `lslidar_driver` C++ 编译过程中再次发生网络失联。失联前已完成板端 Case 6 全目录备份，归档包含 1964 个条目、292381429 字节，SHA-256 为 `c860c5eaf1189e00571788000d596428e5f4bcf019a4fcf0f3e3cd93e82201bf`；系统配置和 CANN、conda、APT 环境复现清单另存于本地 Git 忽略的 `samples/case6/docs/evidence/board-backup/8t-board-run-003/`。板端 CANN 和 conda 软件包没有被替换，容器构建尚未完成，`/scan` 仍待验证。

用户现场确认 Astra S 位于车体前缘、左右居中、水平朝前，扫描中心离地约 150 mm。采用当前 URDF 底板前缘估算 X 为 0.205 m，设置 `base_footprint → camera_link` 平移为 `(0.205, 0, 0.150)` m、RPY 全零。板端 `robot_state_publisher` 发布该变换及激光雷达固定关节，`tf2_echo` 实测连接到 `camera_depth_optical_frame` 后平移仍为上述值，光学坐标转换四元数为 `[-0.5, 0.5, -0.5, 0.5]`。这一处为联合 RViz 可视化所用的初始外参，正式点云融合前仍需测量或标定。联合 RViz 窗口已打开，失联前相机已成功恢复采集。

### 编译前暂停非必要任务

新板再次重新开机后通过 MAC 和 `uptime` 核实为整板重启；根分区可读写，EXT4 错误计数为 0，空闲时可用内存约 6.0 GiB。内核中出现可恢复的 APEI 告警，上次启动内核日志未采集到足够信息，因此不能认定为内存不足、过热、供电或 CANN 故障。电脑 ARM64 模拟构建另在 `libc-bin` 的 `ldconfig` 处理阶段出现 QEMU signal 11，属于不同环境的独立失败。

后续同类驱动构建应在设备静止时进行，先备份 Case 6。关闭本次运行的相机采集、点云处理、RViz 网络接收、导航节点及其他构建任务，记录各自恢复入口。保留系统、网络、SSH、CANN 驱动和 conda 环境。对曾经因高负载重启的 8T 板，从 `CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1` 和 colcon 单任务开始，并查看 `free -h`、`vmstat 1 5`、`df -h`、`uptime`、启动 ID 与内核日志。将消息包和驱动包的构建分别保留增量产物，避免遇到故障时重新全量安装和构建。此流程已写入昇腾 310B 调试插件的崩溃调试和 ROS 2 调试技能。

该工作空间由轮趣 Atlas 源码子集准备。`chassis/r550.py prepare <Atlas ZIP> <workspace>` 可校验厂家 ZIP、应用退出修正并把车型改为 `mini_diff`；在板端用系统 ROS 工具链串行 `colcon build` 构建后，才得到上述安装目录。8T 内存有限，构建需限制包内并发（例如 `CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1`），不要并行编译整个工作空间。厂家源码包再分发许可尚未核实，ZIP 和构建产物不得提交到仓库；地图统计与边界记入 [08-r550-pure-lidar-mapping.md](08-r550-pure-lidar-mapping.md)，原始地图留在板端。换工作空间位置时必须同步修改 `native_room.py` 中的 `ATLAS` 常量。

当前原生导航的构建与运行目录都是固定的：

| 用途 | 固定位置或值 |
| --- | --- |
| 案例根目录 | `~/Ascend310B/samples/case6` |
| 自研驱动构建产物 | `ros2/external/room_driver/install`，不是 `ros2/install` |
| 固定版本 explore_lite 工作空间 | `ros2/external/explore_326cf8a0/install` |
| 房间探索器覆盖层 | `ros2/external/room_explorer/install` |
| 原生导航报告 | `docs/evidence/8T/driver/nav/<时间>-native` 或 `-native-check` |
| 原生导航 ROS 域 | `ROS_LOCALHOST_ONLY=1`，`ROS_DOMAIN_ID=90` |

`build_room_driver.sh`、`build_room_explorer.sh`、`native_room.py` 都会用 `realpath` 核对案例目录必须是上面这个绝对路径；`build_room_driver.sh` 还在底盘串口被占用时直接报错退出。不要把整个案例目录搬走或改名为其它路径后直接运行。

当前构建顺序如下。`build_explore_lite.sh` 只在首次构建或清空外部工作空间后需要；它按固定提交准备上游包。`build_room_driver.sh` 用 CMake 在本机编译自研驱动、运行 CTest，并安装到 `ros2/external/room_driver/install`；它不修改系统包、登录脚本或 CANN/conda 环境。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
N=ros2/src/ascend_r550_navigation
bash "$N/build_explore_lite.sh"        # 首次或上游工作空间缺失时
bash "$N/build_room_driver.sh"
bash "$N/build_room_explorer.sh"
```

原生导航父进程使用 `ascend` Python，但由它拉起的 ROS 子进程会切到干净环境：`PATH=/usr/bin:/bin`、系统 Python 3.10、`PYTHONNOUSERSITE=1`、`ROS_LOCALHOST_ONLY=1`、`ROS_DOMAIN_ID=90`。因此 `native_room.py` 只要求父进程已 `conda activate ascend`；不要求在 ROS 子进程中 source CANN。RViz2 可通过显示器或 Docker 只读转发查看，关闭查看器不会停止板端导航。

先跑不发运动的检查模式，再在有人监护、可立即断电的条件下运行实车模式：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
N=ros2/src/ascend_r550_navigation

python -Bu "$N/native_room.py"                 # 只检查：不调用 enable，不使能电机
python -Bu "$N/native_room.py" --supervised    # 实车：使能，仍须现场监护
python -B "$N/native_room.py" --stop           # 另一个终端请求正常停止
```

`--stop` 通过报告目录里的 `RUNNING`、`STOP` 文件协作停止，不是硬件急停；进程卡死时要在现场切断驱动电源。`native_room.py` 启动前会等待地图和静止 IMU 数据，随后核对从 Nav2 到碰撞监控再到驱动的速度话题发布者是否唯一；使能时的电压检查由驱动执行。当前导航的 `map → odom_combined → base_footprint → laser/gyro_link/base_link` 中，`map → odom_combined` 由 SLAM Toolbox 发布，`odom_combined → base_footprint` 由 EKF 发布，重新安装后 `laser` 的静态变换为前移 0.121 m、高 0.220 m；驱动本身不广播 TF。

## 自研驱动架构

源码位于 `ros2/src/ascend_r550_driver`。默认模式是只读；`native_room.py` 以 `calibration_axis:=room` 启动它，并把输入速度话题重映射为 `/room/safe_cmd_vel`。其他 `calibration_axis` 值 `forward`、`left`、`right` 用于独立标定，`suspended_control` 用于悬空试验；这些都是显式调试模式，不能与正式导航同时运行。

| 模块 | 职责 |
| --- | --- |
| `protocol` | 逐字节组帧、11 字节命令编码、24 字节状态解码、长度/BCC/帧尾校验与计数 |
| `serial_port` | 独占打开串口，`termios` 配置 115200 8N1，`poll` 收发，短写续传，失联关会话 |
| `command_guard` | 单一上游、静止判定、使能、命令与反馈超时、故障锁存和零速帧选择 |
| `control.cpp` | 模式/方向选择、服务、命令范围、扫描/电压/陀螺/轮速反馈保护和换向停稳 |
| `odometry` 与 `driver_node` | 车体速度积分、`/odom` 与 `/imu/data_raw` 发布、电压和电池发布 |
| `main.cpp` | 设备身份与模式校验、单线程事件循环、信号唤醒、退出码和收尾 |

当前实现是**单线程事件循环**，不是独立串口线程模型。`main` 在同一个线程里运行的 `poll` 等待串口和 eventfd；`control::tick()` 在同一线程调用 `SingleThreadedExecutor::spin_some()`，所以参数、选择、使能和 `cmd_vel` 回调按顺序串行处理，不会出现两个线程同时改写待发送帧。串口收包以非阻塞方式读入；正常按 50 ms 周期发送最新命令，进入停车请求时优先写零帧。旧设计文档中的线程划分不应直接套到当前源码。进程收到 `SIGINT`、`SIGTERM` 或 `SIGHUP` 时，信号处理器只写 eventfd，由主线程停止接收新命令、完成零速写入并关闭串口；ROS 默认信号处理器被关闭，避免 Humble 的上下文提前失效。正常退出前会补发三次零速帧，每次间隔约 10 ms。

只读模式以 `O_RDONLY` 打开串口，不写任何帧。控制模式使用 `O_RDWR | O_NOFOLLOW | O_NONBLOCK`，通过 `flock(LOCK_EX)` 和 `TIOCEXCL` 独占设备；控制模式启动时必须是本机 ROS（`ROS_LOCALHOST_ONLY=1`），并核对物理底盘身份。伪终端控制只供测试，必须指向数字编号的 `/dev/pts/N`。串口失联或连续写失败不会自动重连，会结束会话并返回非零状态。

### 串口帧

下行速度帧固定 11 字节。多字节量高字节在前；速度先检查有限性和协议范围，再乘 1000 并向零截断，以有符号 16 位补码写入。标志位在普通速度控制中均为零，不开放充电、扩展或机械臂命令。

| 偏移 | 长度 | 内容 |
| ---: | ---: | --- |
| 0 | 1 | 帧头 `0x7B` |
| 1–2 | 2 | 标志位，普通速度控制固定为零 |
| 3–4 | 2 | `linear.x`：m/s 转 mm/s |
| 5–6 | 2 | `linear.y`：差速车固定为零 |
| 7–8 | 2 | `angular.z`：rad/s 转 mrad/s |
| 9 | 1 | BCC：字节 0–8 逐个异或，初值零 |
| 10 | 1 | 帧尾 `0x7D` |

零速帧为 `7B 00 00 00 00 00 00 00 00 7B 7D`。编码器拒绝非零 `vy`、`vz`、`wx`、`wy`；协议可表示范围约 ±32.767 m/s 或 rad/s，绝不代表允许控制到该数值。命令守卫先限制在 ±0.5 m/s、±0.5 rad/s，再由各模式范围和上层导航参数收紧。

上行状态帧固定 24 字节：

| 偏移 | 长度 | 内容 |
| ---: | ---: | --- |
| 0 | 1 | 帧头 `0x7B` |
| 1 | 1 | `flag_stop`：0 表示使能，非零表示失能 |
| 2–7 | 6 | `vx`、`vy`、`wz`，有符号 16 位，各除以 1000 得 m/s、m/s、rad/s |
| 8–13 | 6 | `ax`、`ay`、`az`，有符号原始计数除以 1671.84 得 m/s² |
| 14–19 | 6 | `gx`、`gy`、`gz`，有符号原始计数乘 0.00026644 得 rad/s |
| 20–21 | 2 | 供电电压，无符号毫伏除以 1000 得 V |
| 22 | 1 | BCC：字节 0–21 逐个异或 |
| 23 | 1 | 帧尾 `0x7D` |

解析器按帧头识别 24 字节主状态帧（`0x7B`/`0x7D`）、19 字节辅助帧（`0xFA`/`0xFC`）和 8 字节辅助帧（`0x7C`/`0x7F`）。只有长度、帧尾和 BCC 全部通过的主状态帧才更新反馈时间、解析结果和 ROS 消息；辅助帧计入 `auxiliary`；坏帧计数后丢弃首字节继续搜索，允许载荷中出现帧头或帧尾。坏帧不会续期反馈或命令。有效主帧约 20 Hz；同一批读取到多帧时逐帧接收时间几乎相同，并计入 `batched`，因此不能用回调次数直接推算采样周期。

`flag_stop` 是非零即失能的反馈标志，不是“车轮已停稳”的证明。24 字节状态帧没有左右轮独立计数、下位机时间戳、命令序号或 PWM/PI 参数；不能从中读取或回放电机速度环内部状态。转向符号当前直传串口：ROS 正 `angular.z` 表示左转，正 `linear.x` 表示前进。这个约定由悬空和落地实测的轮向、里程计与 IMU 交叉支持；手册文字和 ros 约定不一致时，不应同时在驱动和导航层反号。

### ROS 2 接口

节点名为 `ascend_r550_driver`，服务名中的 `~` 解析为 `/ascend_r550_driver/*`。消息使用驱动发布时的单调时钟接收时刻作为 `header.stamp`；里程计和 IMU 来自同一条状态帧，因而时间戳相同。

| 方向 | 话题或服务 | 约定 |
| --- | --- | --- |
| 订阅 | `/cmd_vel`（`Twist`） | 可靠、队列深度 1；只接受 `linear.x` 与 `angular.z`。正式导航重映射为 `/room/safe_cmd_vel` |
| 订阅 | `/scan`（`LaserScan`） | 仅在控制模式；只能有一个发布者；`frame_id` 必须为 `laser`，至少 100 个有限回波处于 0.15–20 m，消息年龄小于 350 ms |
| 发布 | `/odom`（`Odometry`） | `frame_id=odom`、`child_frame_id=base_footprint`，约 20 Hz；发布位姿、线速度与角速度，不广播 TF |
| 发布 | `/imu/data_raw`（`Imu`） | Best Effort，约 20 Hz；`gyro_link`，只含角速度、加速度，`orientation_covariance[0] = -1` |
| 发布 | `/battery_state`（`BatteryState`） | 约 1 Hz；电压为实测值，未知电流、容量、百分比等填 `NaN` |
| 发布 | `/PowerVoltage`（`Float32`） | 约每 600 ms 一次，单位 V，兼容旧观察器 |
| 发布 | `/ascend_r550_driver/enabled`（`Bool`） | `room` 模式约 10 Hz，表示驱动内部是否处于使能状态，不是停车反馈 |
| 服务 | `~/enable`（`SetBool`） | `True` 请求使能，`False` 撤销目标并停车；返回成功不等于车轮已停稳 |
| 服务 | `~/clear_fault`（`Trigger`） | 仅在未使能、未断线且反馈静止新鲜时清除故障锁存；不回放旧命令 |
| 服务 | `~/hold_navigation`、`~/recover_navigation`（`Trigger`） | 导航传感器异常时停驱，并在可恢复原因、静止反馈、新鲜扫描、单一控制源及正常电压下重新使能 |
| 发布 | `~/stop_reason`（`String`） | 驱动状态及停驱原因，10 Hz |
| 服务 | `~/select_forward`、`~/select_left`、`~/select_right` | `room` 模式下选择独立动作轴；只能在待命/停止态选择 |
| 服务 | `~/select_navigation` | 当前 `native_room.py` 使用的选择服务；选择后才允许一次使能 |
| 服务 | `~/select_track`、`~/select_reverse_track` | 旧分段试验的兼容选择项，不是当前原生导航入口 |

`room` 模式下，选择服务成功要求当前处于待命/停止态、命令话题只有一个发布者且扫描新鲜；成功后会记录本次动作轴，失败则保持原轴。显式使能成功即消耗这次选择，下一次显式使能必须重新选择；使能失败不会消耗选择。`clear_fault` 只把状态退回等待。导航故障恢复由专用服务原子完成，人工停驱会撤销自动恢复权限。当前原生导航只使用 `select_navigation`，避免热切换到纯转向模式。

### 使能、命令与故障状态

使能前，驱动和启动器分两层检查静止性：`native_room.py` 最多等 10 秒，要求最近 60 帧原始 `gz` 都小于 0.04 rad/s，且 60 帧均值绝对值小于 0.01 rad/s，随后才计算偏置；`/imu/data_raw` 在偏置节点外保持原始值。驱动自身在 `enable` 时还要求最近反馈连续三帧速度为零、反馈年龄小于 150 ms、当前 `abs(gz) < 0.07 rad/s`、电压在窗口内、`/scan` 新鲜、命令话题只有一个发布者，且已完成至少 2 秒预热（`room` 模式还要先选择动作轴）。上电后的前约 10 秒是 STM32 初始化时间，不应在这段时间发运动命令。

使能后第一条速度消息必须是中性零速，驱动借此绑定发布者 GID；之前缓存的非零旧目标不会执行。之后每条 `cmd_vel` 都重新检查单一发布者、有限值、模式允许范围和扫描新鲜度。导航允许范围为 `vx ∈ [-0.08, 0.10] m/s`、`|wz| ≤ 0.401 rad/s`，并且拒绝纯偏航。RPP 的期望速度是 0.07 m/s，速度平滑器输出上限为前进 0.07 m/s、倒车 0.05 m/s、偏航 ±0.22 rad/s。独立标定模式中，`forward` 只允许 `vx ∈ [0, 0.10]` 且无偏航，`left`/`right` 只允许对应方向的纯转向且 `|wz| ≤ 0.40 rad/s`。历史悬空测试的 ±0.50 m/s、±0.50 rad/s 属于诊断量。

进入使能后，正常停车零速可保持待命；但任何非零命令超过 300 ms 没有再发布，或者反馈超过 150 ms 没有新有效帧，都会撤销目标、写零并锁存故障。导航模式还要持续满足扫描年龄小于 350 ms；扫描超时、多个发布者、电压越界、`abs(gz)` 超限、轮速反馈异常或动作切换都会走同一停机路径。导航模式不设固定使能期限，由命令、反馈、扫描和电压等门限持续约束；独立标定模式有使能时限：`forward` 约 9 秒、左右转约 16 秒，超时即撤销使能。当前导航换向时，必须同时满足最近三帧零反馈和**距最近一次非零命令至少 1 秒**；命令写出非零帧或任何一轮速度非零都会清掉静止计数。这个 1 秒门限覆盖实测约 0.7–0.8 秒的起步响应，避免把“尚未起步”误判为“已经停稳”。

故障原因记录在 `disarmed reason=...` 日志中，可能为 `stale_feedback`、`stale_command`、`disabled`、`invalid`、`sources` 或 `disconnected`。`invalid` 覆盖类别很广，排查时必须同时看日志同一行的 `scan_ok`、`volts`、`gyro`、`vx`、`wz`；不要只根据 `invalid` 猜单一项。故障锁存后不会自动重新使能。

### 退出与返回码

| 退出码 | 含义 | 操作 |
| ---: | --- | --- |
| 0 | 主循环正常结束，收尾时零速写入和串口关闭成功 | 仍要检查实际轮速；零速写入不等于下位机已执行 |
| 1 | 启动参数、设备身份、环境或运行异常，进程未能正常建立会话 | 按错误文本查串口、路径、本机 ROS 和配置 |
| 2 | 串口链路失联，或收尾时无法确认零速已写出 | 立即从现场切断驱动；检查线缆和供电后再重启 |

`native_room.py` 会逐个检查所有子进程的退出码并打印 `cleanup exit` 或 `cleanup error`；正常操作停止会以 `operator stop` 异常退出（非零），若同一路径还有子进程清理异常，原始异常会优先，清理错误只打印到 stderr。进程被 `SIGKILL`、主控掉电或 USB 被拔出时，上位机没有机会补发零速；目前也没有已确认可依赖的下位机断联看门狗，因此主机日志里的零速只代表“已写串口”，不代表“车已停”。

原厂轮趣 Humble 驱动的旧退出问题只作历史对照：它在 `SIGINT`/`SIGTERM` 后可能打印 `failed to create guard condition`，但退出码仍为 0；根因是异步关闭 ROS 上下文后，主线程又用自由函数 `spin_some` 创建执行器。自研驱动用主线程事件循环、eventfd 唤醒和退出前写零避免了这条路径。无论哪种驱动，都不能用“退出码 0”证明实车已停稳。

## 标定值与实测边界

### 当前几何、轮距与速度

| 项目 | 当前值 | 适用范围 |
| --- | --- | --- |
| 整车标称尺寸 | 271 × 189 × 151 mm；产品最大速度 1.2 m/s | 轮趣 R550 手册的差速版数据，不是可用导航速度 |
| 驱动轮距 | 约 160 mm 作为名义值；URDF 为 159.526 mm；另有固件源码给出 177 mm，实装版本未确认 | 只用于蓝牙/轮速反算与运动学解释，不进入当前里程计积分 |
| 轮径与编码器计数 | 未实测；电机型号 MG513，500 线 AB 相 GMR，减速比和计数位置未核实 | 不能据里程计或 BLE 读数直接改写轮径 |
| 雷达安装 | 雷达中心位于轮轴前方 0.121 m、高 0.220 m、左右居中、朝向不变 | 当前静态 TF 使用 x=0.121、z=0.220；换支架后重测 |
| 当前规划足迹 | 轮轴坐标前 +0.287 m、后 −0.070 m、左右 ±0.120 m | 半宽和最大前伸有现场实测依据；后伸是按模型与长度差估算，不是制动距离 |
| 观测点净空 | 0.35 m | 当前 `room_explorer` 选观测点和 `room.yaml` 到达容差使用；不是通用制动或碰撞半径 |
| 当前导航速度与偏航上限 | RPP 0.07 m/s；平滑器前进 0.07 m/s、倒车 0.05 m/s、偏航 ±0.22 rad/s；驱动接受范围见上节 | 本地修订，待板端验收 |

当前没有写入任何永久里程计比例或轮径修正：`aipro_8t_diff.yaml` 中 `linear_scale`、`left_scale`、`right_scale` 均为 1.0。注意 `left_scale` / `right_scale` 的代码含义是“正向 `wz`（左转）/负向 `wz`（右转）的偏航比例”，不是左右轮各自的半径系数。里程计直接积分 STM32 已合成的车体 `vx`、`wz`，不读取轮距、轮径或左右轮独立速度；轮距 0.160 m 只用于蓝牙轮速和转弯方向反算。当前用户不能通过改轮距来修正里程计比例。

诊断和旧试验按 `v_left = vx − 0.08·wz`、`v_right = vx + 0.08·wz` 反算左右轮，左转为左后/右前，右转为左前/右后。BLE 的 A 帧只给左右轮速度绝对值（cm/s 取整），不带方向；它和里程计共用编码器，不能独立证明车轮转动。悬空 0.50 m/s 前转时，原厂 ROS 与蓝牙两条路径都测得里程计稳态约 0.4996 m/s、BLE 两轮约 44.4 cm/s，量级差约 11%；这是显示/换算口径，不可直接当作轮径修正系数。

独立落地标定曾被设为一个方向单独测一遍：0.10 m/s 直行 50 cm 时，雷达估计前进约 48.8–49.7 cm，里程计停稳位置约 47.1–48.4 cm；写零后里程计还走约 4.3–4.9 cm。这些数没有卷尺或独立外部真值，雷达与里程计也不是计量真值，只能作为该场地、该速度的交叉核对；不能把 4–5 cm 当作通用制动距离或避障安全余量。更早的 42 cm 转向门槛只属于历史落地试验；35 cm 现在只是观测点净空，二者都不替代当前 `FootprintApproach` 和现场监护。

### 起动、停车与速度环

- 起转延迟是秒级的，且不是固定常数。悬空 0.40 rad/s 左转中，原厂与自研都出现约 1.5–2.4 秒级的首次明显响应；后续自研悬空测试约 1.4–1.8 秒，落地早期记录可达约 3.4 秒。不能因 2–3 秒观察窗内没有响应就断言“不支持原地转向”，也不能把某次观测延迟写死成下一次的预设等待时间。
- 停车响应慢于“主机写零”。悬空 0.50 m/s 直行/倒车从发零到两轮反馈归零约 1.6–1.8 秒，0.40–0.50 rad/s 转向约 0.5–0.85 秒；地面 0.10 m/s 的额外位移是上述约 4–5 cm。主机完整写入、STM32 收包、轮速归零三者不能混为同一时刻。
- 悬空 0.40/0.50 rad/s 自研转向还出现明显超调和左右轮先后响应：峰值约 0.64–0.97 rad/s，部分记录的相对超调约 32%–94%，不同轮次差异大。轮速、编码器和蓝牙共用同一套编码器，不能当作独立机械真值；不同方向、初值和电源下差异明显。
- 独立标定程序曾用分段减速和 IMU 航向闭环，把少数 90°/180° 转向的误差压到 ±5° 以内；但需要分方向调提前量、特定场地清场和重复试验，右转不能简单镜像左转，也没有覆盖不同地面、电量与载荷。后续自主转向又多次出现约 20°–34° 的停车余转，以及写零后约 2.5 秒才明显起转、累计约 32° 的迟发运动。这组旧闭环结果没有接入当前导航，不能用来声称原地旋转已安全。
- 速度环侧：蓝牙只读回读显示遥控速度 500 mm/s、`Kp=300`、`Ki=300`、`LineDiffParam=50`；这些是控制器设定，不是 ROS 角速度上限。随车源码为 100 Hz 增量 PI，零速时比例项撤销但积分历史可残留；离线函数回放能在固定零反馈下复现“零目标仍保留输出”，但不能证明实车迟发就是该原因。通信接口读不到左右 PWM、下位机收包时刻和编码器逐帧计数，因此不能用现有日志把迟到、超调和停车余转归到单一环节。当前保持 PI、Flash、固件和纠偏值不变。

### 雷达回波与可见范围

雷达每圈 1667 束，约 83 ms 一帧（约 12 Hz）。早期配置把 110°–250° 扇区裁掉，后方约 140° 无有效覆盖；当前顶层原生模式不再裁剪扫描扇区，但车体、支架和线缆仍会遮挡，单层扫描面也不能当作完整环视。旧 `--inspected-posts` 的固定回波表只适用于当时支架和那批扫描，换雷达或移动支架必须重标定，也不是当前 `native_room` 的安全过滤表。

车体立柱曾在轮轴两侧约 25–35 cm 产生近点，触发早期直行/转向停车；把 42 cm 或 20 cm 作为通用判据会误停，也会掩盖真正盲区。当前原生导航不再使用旧的逐束回波表或临时扇区过滤，而是用当前足迹、代价地图和方向性 `FootprintApproach`；不能用旧过滤区间去“消除”新出现的近点。

## 安全限制与已知缺陷

### 倒车、原地旋转与 `BodyStop`

- **倒车：过去禁用，现在允许。** 早期没有后方感知，且落地制动/转向余转未标定，所以曾禁止倒车恢复。当前 `SmacPlannerHybrid` 使用 `REEDS_SHEPP`，允许前进/倒车弧线，`reverse_penalty: 10.0` 只是提高倒车代价；行为树恢复使用 `BackUp 0.30 m @ 0.05 m/s`。驱动 `navigation` 模式接受负 `vx` 的倒车弧线，但仍拒绝纯偏航。倒车不是“后方安全”的证明：雷达后方遮挡和低矮障碍仍存在，必须在有人监护、已确认后向净空的场地验证。
- **原地旋转：仍禁用。** 当前 RPP `use_rotate_to_heading: false`，行为树没有 `Spin` 节点，驱动 `allowed()` 拒绝 `vx == 0` 且 `wz != 0` 的纯偏航。原因是实测落地停车存在明显余转和偶发迟发运动，无法用固定的“发零提前量”保证角度和净空。差速车目前只能通过前进或倒车弧线转向；`minimum_turning_radius: 0.40 m` 是路径曲率约束，不是底盘只能以该半径原地转。
- **`BodyStop` 已退出当前配置。** 旧版曾用全向多边形 `BodyStop`（前 0.35 m、后 0.13 m、左右 ±0.245 m）在任意方向接近障碍时停车；但同一障碍也会挡住 `BackUp`，并且代价地图可能把机器人当前格标成致命占用，导致 `Starting point in lethal space` 和恢复动作互相等待。当前 `room.yaml` 只保留方向性的 `FootprintApproach`：依据局部代价地图足迹，沿当前速度预测 3 秒、步长 0.05 秒并提前减速/停车。代价地图碰撞检查、RPP 预测、驱动扫描时效和串口零速检查仍在；停止后可以倒车离开再重新规划。代价是侧后方和不在预测路径内的近障碍不再由全向多边形兜底，监护和现场净空不能省。
- **低矮障碍和动态障碍是结构盲区。** 最新顶层安装后单层二维雷达扫描面离地 0.220 m；鞋、线缆、门槛、玩具、宠物等低于扫描面且不穿过该平面的物体不会产生有效回波，不会进入代价地图，也不会触发 `FootprintApproach`。玻璃、反光面、细腿和鞋带同样不可靠。系统没有行人身份识别、轨迹预测或提前制动保证；当前配置去掉全向停车区后，更必须在封闭区域有人监护。

### IMU 静止与电压门限

`native_room.py` 的静止门限是启动使能的前置条件，不是可跳过的提示：上电后保持车体静止约 10 秒；等待最近 60 帧 `gz` 全部小于 0.04 rad/s 且均值绝对值小于 0.01 rad/s；任一条件不满足就退出。驱动侧还要求反馈连续三帧速度为零、使能时 `abs(gz) < 0.07`。不要把“`/imu/data_raw` 有消息”当作静止通过。

历史记录出现过车轮静止、原始轮速为零，但陀螺仪约 +2.27 rad/s、融合航向持续漂移的异常；重启底盘后恢复，根因未确认。因此启动检查看均值、幅度、连续性和融合行为，不只检查话题存在。IMU 没有有效绝对姿态（`orientation_covariance[0] = -1`）；当前 EKF 只融合 `/odom` 的 `vx` 和偏置后的 `/nav_imu` yaw 角速度，导航文档要求关闭绝对 yaw 融合。若改用其它滤波或姿态源，必须另行验证。

当前驱动在 `10.8 V < V < 12.7 V` 之外撤销使能；这比随货手册“> 10 V 可上电”更严格，是为运动留的软件窗口。电压样本在正常空载时约 11.1–12.0 V，接近 10.8 V 时电机负载和雷达建图都可能让读数跌破门限。不要修改门限、绕过电压检查或用更高速度“冲过去”；先充电、检查电源和负载。

### 尚未解决或不能外推的边界

- 起动慢、超调和停车余转的根因尚未定位；当前只验证了在低速度、有人监护和限时动作下的使用，不能外推为长时间自主运行。
- 低矮障碍、透明/反光表面、动态行人和突然进入盲区的物体不在单层雷达的保护范围内；`FootprintApproach` 是方向性预测，不是全向防撞。
- 串口偶发坏 BCC/坏帧尾会被丢弃并计数；启动集中收帧时偶尔出现，单独一帧不能证明硬件故障，运动控制期持续出现或伴随失联时要停车排查，不能把计数清零后忽略。
- 当前原生导航已完成的是有人监护、部分地图的连续到点；探索器暂停、没有可用边界或人工 `--stop` 都不等于整房覆盖。地图已知格比例不能代替缺失区域检查，更不是低矮障碍安全证明。
- 当前导航的证据只覆盖 8T 和这套安装/地面/电源；20T、改装支架、不同地面、不同电量或载荷均需重新标定和重新验收。

## 常见故障对照

| 现象 | 优先检查 | 处理 |
| --- | --- | --- |
| 构建报 `wrong case`、路径校验失败或串口忙 | 当前目录是否为固定案例根；`fuser -v /dev/wheeltec_controller`；是否还有原厂/旧试验进程 | 停掉占用者，切到固定目录；不在旧工作空间上覆盖构建 |
| 设备身份不符、找不到别名 | `readlink -f`、`/dev/serial/by-id`、两个 serial 是否为 `0002`/`0001` | 重新插拔并核对 udev；不要改成 `ttyACM0/1` 硬编码；检查是否接反或两台设备共用一路 |
| `enable` 返回失败 | 是否先 `select_navigation`；命令话题是否只有一个发布者；`/scan` 是否新鲜；电压和 `gz` 是否满足；是否仍在 2 秒预热/10 秒初始化 | 查看 `~/enabled`、`scan_ok`、`volts`、`gyro`；清故障后重新选择再使能 |
| `enable` 成功但马上 `disarmed reason=invalid` | 是否发出纯偏航、超出模式的 `vx/wz`、多发布者、旧扫描、电压越界、陀螺或轮速反馈尖峰 | 用日志同行的 `scan_ok/volts/gyro/vx/wz` 定位；不要只调大阈值，不要自动重试 |
| 命令发出后几秒才动，或短测完全没动 | 是否仍在起转延迟窗口；主机写串口与轮速反馈是否都在；物理轮是否被阻力卡住 | 保留低速度和人工监护；不要连续补发或改 PI/Flash；以实际轮速和反馈为准 |
| 写零后仍转、迟发运动或停不稳 | 串口是否仍在写非零；`flag_stop`；轮速/IMU；是否存在下位机积分残留 | 立即现场切断驱动；不要继续执行大角度或载人附近动作；当前仍禁用原地旋转 |
| `/odom`、`/imu/data_raw` 无消息或突然停 | 驱动进程退出码、是否已打开串口、是否发生坏帧或断链；ROS 域是否同为 90 且本机 | 看 `driver.log` 与退出码；退出 2 时先断驱动电源；不要把读不到数据当作静止通过 |
| `/scan` 缺失或扫描过期 | M10P 是否启动；`/dev/wheeltec_lidar` 是否 `0001`；固定 Atlas 雷达路径是否存在；是否只有一个雷达发布者 | 先修设备/驱动；驱动控制模式会因扫描过期拒绝命令，不能下发放宽扫描保护的配置 |
| 导航反复 `Failed to make progress`、`BackUp failed` 或 `Starting point in lethal space` | 当前配置是否仍含旧 `BodyStop`；TF 年龄；局部/全局代价地图；机器人起点是否被标成占用 | 使用当前 `FootprintApproach` 配置；检查 TF/SLAM 负载和代价地图清理；不要用提高速度或关掉碰撞保护绕过 |
| `Goal failed` 且日志有 TF 外推/过期 | `map → odom_combined` 时间戳是否重复或滞后；SLAM 是否占满执行器；雷达、底盘反馈是否卡顿 | 属于导航链路问题；按当前 navigation 文档检查时间戳和负载，不能只看 `/tf` 频率或只怪底盘 |
| 退出时打印 `failed to create guard condition` | 是否运行了旧的原厂 `wheeltec_robot_node` | 当前正式链路用自研驱动；旧驱动退出码 0 也不证明已停车，检查串口和轮速 |
| 里程计与蓝牙/雷达读数不一致 | 是否把 0.50 m/s 悬浮值、BLE 刻度或单次标定当作真值；左右轮是否打滑 | 保持比例 1.0；用独立地面标线或外部测距复核；不要用里程计验证自身比例 |
| 低矮物体、线缆或突然横穿的人没有被停住 | 物体是否低于约 0.15 m 扫描面；是否在动态进入盲区；是否只有方向性预测 | 这是当前方案的结构性边界；停止使用、清理场地并保持人工可断电 |

## 参考资料

- [ROS 2 Humble Ubuntu 安装说明](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)
- [轮趣 R550 / V550 产品手册（差速版参数在第 5 页）](https://www.wheeltec.net/R550.pdf#page=5)
- [Nav2 Humble 文档](https://docs.nav2.org/)
