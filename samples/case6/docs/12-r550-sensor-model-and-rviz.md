# R550 小车模型、传感器安装与 Docker RViz2

本文记录 R550 搭载 M10P 激光雷达、Orbbec Astra S 深度相机时的模型、TF 外参与桌面可视化配置。更换上位机而保持传感器安装位置时，可以直接复用这些文件。

## 本地源文件

| 文件 | 用途 |
| --- | --- |
| [r550.urdf](../ros2/rviz/r550.urdf) | 小车三维外观、车体坐标系和传感器固定安装变换 |
| [combined.rviz](../ros2/rviz/combined.rviz) | 激光雷达、RGB、深度图、点云和小车模型的联合视图 |
| [live.rviz](../ros2/rviz/live.rviz) | SLAM 地图和小车模型视图 |
| [run_live.sh](../ros2/rviz/run_live.sh) 和 [map_relay.py](../ros2/rviz/map_relay.py) | 自主建图的 SSH 单向转发与桌面 RViz2 启动入口 |
| [map_palette.frag](../ros2/rviz/map_palette.frag) | 地图视图的调色板着色器，适用于本机 OpenGL 4.5 软件渲染环境 |
| [run_combined.sh](../ros2/rviz/run_combined.sh) | 电脑端 Docker 联合视图启动入口 |
| [astra_preview](../ros2/astra_preview/) | 相机预览、DDS 单播配置和桌面镜像 Dockerfile |
| [lidar_driver](../ros2/lidar_driver/) | 板端 M10P 驱动容器及机器人模型启动脚本 |
| [lidar_m10p_top.yaml](../ros2/src/ascend_r550_navigation/config/lidar_m10p_top.yaml) | M10P 顶层安装时的 ROS 2 驱动参数 |

模型采用蜂蜜黄和奶油白配色，前方深蓝面罩上的青色双眼标示车头。外观尺寸为教学示意值（`inferred`）。URDF 通过缩放 [r550_shell.stl](../ros2/rviz/r550_shell.stl) 和 [r550_disc.stl](../ros2/rviz/r550_disc.stl) 构建圆角外壳、车轮和雷达，颜色由文件开头的 `<material>` 定义。换机时复制整个 `ros2/rviz/` 目录。导航足迹由导航配置负责。

## 传感器安装坐标

`base_footprint` 原点位于两驱动轮轴连线中点在地面的投影。采用 ROS 车体坐标约定，X 轴向前、Y 轴向左、Z 轴向上，平移单位为 m，RPY 单位为 rad。

| 固定变换 | X (m) | Y (m) | Z (m) | Roll / Pitch / Yaw | 依据 |
| --- | ---: | ---: | ---: | --- | --- |
| `base_footprint → base_link` | 0 | 0 | 0 | 0 / 0 / 0 | 当前 URDF 定义 |
| `base_footprint → laser` | 0.121 | 0 | 0.220 | 0 / 0 / 0 | 用户确认雷达抬到顶层，扫描平面离地 220 mm，前移 121 mm、左右居中、朝向不变 |
| `base_footprint → camera_link` | 0.205 | 0 | 0.150 | 0 / 0 / 0 | 用户确认相机与前底板边缘对齐、左右居中且水平，高度 150 mm；205 mm 前移量由当前模型估算，`inferred` |

M10P 雷达数据的 `header.frame_id` 为 `laser`，驱动保留 360° 扫描，配置中的 `min_range` 为 0.15 m。雷达固定变换由机器人模型发布。Astra 驱动启用 `publish_tf`，负责从 `camera_link` 到相机各自身及光学坐标系的变换，深度点云使用 `camera_depth_optical_frame`。如果更换支架、改变扫描平面或镜头位置，需按实测位置修改 `mount_laser` 或 `mount_astra` 的 `<origin>`，并核查相机光学外参。

### 更换上位机安装高度后的雷达复查

2026-12-19，用户将系统移到另一块香橙派 AIpro 8T（无线 MAC `28:f5:2b:a7:e9:a0`），新板安装位置更高。先停止自主导航启动，单独运行雷达驱动进行静止实测。两批各 120 帧、1667 束完整圆周扫描，接收频率 11.04 Hz 和 10.80 Hz，所有 10° 扇区均有有效回波。第一批全圈均未检测到小于 0.30 m 的有效近处回波，后方 ±45° 的最近有效回波为 0.459 m。第二批后方 1° 区间中，仅 −168° 与 −167° 未取得有效回波，其余区间可以接收环境反射。未观察到大范围后方遮挡（`observed-pass`），两处细小缺测是否由安装结构引起尚需使用已知反射目标验证。雷达最小量程仍为 0.15 m，小于该距离的车体遮挡不能仅凭没有近距回波排除。证据位于板端 `docs/evidence/8T/driver/nav/20261219-154035-rear-scan/rear_scan.json` 与 `20261219-154110-rear-scan/rear_scan.json`。

将高过雷达扫描面的纸箱放到用户确认的右后方约 60–80 cm 后，复扫 120 帧，频率 10.83 Hz，−168°、−167° 仍持续缺测，−170° 至 −160° 整扇区最近有效回波为 2.624 m，未得到预期的箱体距离（`observed-fail`）。本次结果不能排除局部遮挡，待直接后方已知目标复测。原始证据为 `docs/evidence/8T/driver/nav/20261219-154226-rear-box/rear_scan.json`。

用户进一步确认正后方为墙体，雷达中心至墙体约 1 m。纸箱复扫中 −180° 至 −170° 的最小有效值为 3.004 m、+170° 至 +180° 为 1.275 m，和现场近墙距离不完全一致。后向感知无法完成已知目标验收（`observed-fail`），需复核新开发板及线缆是否进入雷达扫描面、雷达物理朝向是否匹配当前 TF，并以无遮挡的已知墙面重复验证，之后恢复实车自主探索。未调整雷达角度屏蔽或最小量程。

以实际后墙为参照再次短时扫描 30 帧，10.82 Hz，后方 ±45° 内全部 1° 区间至少获得一次有效回波，之前的两个缺测角度也恢复；正后方 −180° 至 −170° 与 +170° 至 +180° 的中位距离分别为 0.662 m 和 0.667 m，邻近 −170° 至 −160° 与 −160° 至 −150° 的中位距离为 1.058 m、1.053 m。当前后向扫描可正常获取墙体及环境回波，未观察到持续扇区遮挡（`observed-pass`）。用户提供的墙距为约值。记录 `docs/evidence/8T/driver/nav/20261219-154559-rear-wall/rear_scan.json`。

## 更换开发板后的启动顺序

板端使用 ROS 2 Humble 系统环境，目录为 `~/Ascend310B/samples/case6`。先按[深度相机驱动与预览文档](05-r550-astra-s-rgbd-camera.md)复用已编译的 Astra S 工作空间 `ros2/astra_ws`，按[底盘导航文档](07-r550-native-navigation.md)核对当前雷达驱动和串口。当前 M10P 容器使用 `case6-m10p:humble`，稳定串口路径为 `/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0001-if00`，更换硬件后用 `ls -l /dev/serial/by-id/` 核对。

本次 DDS 使用域 78、Cyclone DDS 单播。当前电脑地址为 `192.168.1.77`，板端为 `192.168.1.100`，更换开发板后根据实际局域网 IP 调整以下文件。

| 配置文件 | 需核对的字段 |
| --- | --- |
| `ros2/astra_preview/board.xml` | `NetworkInterface`（当前 `wlan0`），`Peers`（电脑及板端地址） |
| `ros2/astra_preview/docker.xml` | `ExternalNetworkAddress`（电脑 LAN IP），`Peers`（新板 LAN IP），容器网卡 `eth0` |
| `ros2/astra_ws/dds/board.xml` | M10P 容器和模型发布脚本使用此路径，内容与更新后的板端配置一致 |

在开发板上，同步修改后的板端配置，在三个独立终端分别执行以下命令。已运行的相机、雷达或对应 TF 发布节点可直接复用。联合传感器显示使用下列感知节点，无需启动底盘电机驱动。

```bash
cd ~/Ascend310B/samples/case6
mkdir -p ros2/astra_ws/dds
cp ros2/astra_preview/board.xml ros2/astra_ws/dds/board.xml
```

```bash
# 终端一：相机预览，RGB/深度 640×480，点云 80×60
cd ~/Ascend310B/samples/case6
bash ros2/astra_preview/run_board.sh
```

```bash
# 终端二：M10P 激光雷达，复用已构建的驱动镜像
cd ~/Ascend310B/samples/case6
bash ros2/lidar_driver/run_lidar.sh
```

```bash
# 终端三：固定安装坐标
cd ~/Ascend310B/samples/case6
bash ros2/lidar_driver/run_model.sh
```

运行完整 Nav2/SLAM 系统时，若已有节点发布同名车体及传感器 TF，沿用该节点发布的变换，避免重复发布。上述脚本在隔离的 ROS 系统环境或 ROS Docker 中运行，可复用现有 CANN 和 conda 环境。

## Windows 电脑启动 Docker RViz2

在启用了 WSL2、WSLg 和 Docker Desktop WSL 集成的电脑上，从 WSL 终端进入本地 case6 仓库位置。例如本机使用 `D:\Github\Ascend310`。

```bash
cd /mnt/d/Github/Ascend310/samples/case6
docker image inspect case6-astra-dds:humble >/dev/null
```

如镜像尚不存在，可在电脑端通过现有 Dockerfile 创建一次。

```bash
docker build -t case6-astra-dds:humble ros2/astra_preview
```

启动联合视图。

```bash
bash ros2/rviz/run_combined.sh
```

脚本使用本地镜像 `case6-astra-dds:humble`，将模型目录只读挂载到 `/robot`，将 DDS 配置目录只读挂载到 `/viewer`，使用 WSLg X11 显示窗口，将 UDP 26910–26929 端口映射至电脑，运行 `rviz2 -d /robot/combined.rviz`。如已存在同名容器，可使用 `docker restart case6-combined-rviz` 重新加载当前文件。修改模型配色或 RViz 配置后重新打开窗口即可生效，无需重新构建任何驱动镜像。

## RViz2 显示配置与检查

| 显示项 | 数据或路径 | 设置 |
| --- | --- | --- |
| Global Options | `base_footprint` | Fixed Frame，30 FPS 渲染上限 |
| RobotModel | `/robot/r550.urdf` | Description Source = File，Visual Enabled |
| LaserScan | `/scan` | Flat Squares，15 mm，黄色 |
| PointCloud2 | `/camera/preview/depth/points` | Points，3 px，按 Z 轴着色 |
| RGB | `/camera/preview/color/image_raw/compressed` | JPEG 压缩预览 |
| Depth | `/camera/preview/depth_full/image_raw/compressedDepth` | 压缩深度预览，动态范围归一化 |

传感器订阅使用 Best Effort、Volatile、队列深度 1。启动时 Orbit 距离 2.0 m，可使用鼠标滚轮缩放查看小车模型。两个视图都把本地 `ros2/rviz/` 只读挂载到 `/robot`，RobotModel 统一从 `/robot/r550.urdf` 读取模型，网格引用为 `file:///robot/r550_shell.stl` 和 `file:///robot/r550_disc.stl`。后续修改外观只需维护这一组文件，重新打开相应视图即可。

可在电脑端对正在运行的联合视图容器检查话题和固定变换。

```bash
docker exec case6-combined-rviz bash -lc '
  source /opt/ros/humble/setup.bash
  ros2 topic list
  timeout 8 ros2 run tf2_ros tf2_echo base_footprint laser
'
docker exec case6-combined-rviz bash -lc '
  source /opt/ros/humble/setup.bash
  timeout 8 ros2 run tf2_ros tf2_echo base_footprint camera_link
'
```

`tf2_echo` 持续监听，由 `timeout` 正常结束。检查变换与本节坐标表一致，同时在 RViz2 确认各显示项有有效话题与 TF。传感器帧率、网络性能等已有板端测量记录见[相机 DDS 实测](05-r550-astra-s-rgbd-camera.md)。更换硬件后重新核对接收和显示，外参精确度以实际标定为准。

## 自主建图时查看小车位置

自主导航、融合建图与自动返航统一使用 [`live.rviz`](../ros2/rviz/live.rviz) 和 [`run_live.sh`](../ros2/rviz/run_live.sh)。历史联合传感器视图使用 `combined.rviz`，其 Fixed Frame 为 `base_footprint`；临时保存地图查看容器 `r550-saved-*` 仅显示保存的栅格地图。三种入口的显示项和视角不同。接手自主导航调试时直接调用 `run_live.sh`，复用当前模型、调色板及配置，不另行创建 RViz 配置。

需要同时查看 Astra S 实时 RGB 时，板端启动参数增加 `--rgb-preview`，电脑在 `run_live.sh` 的主机参数之前增加 `--rgb-preview`。该可选显示支路对 RGB 帧先节流至 5 Hz，再进行 JPEG 压缩，RViz2 在已有地图视图中自动启用 `Astra S live RGB` 图像面板。禁电静止测试电脑接收约 4.05 Hz，详见[文档 16](16-r550-lidar-rgbd-comparison.md#可选的同步-rgb-预览)。

| 自主建图视图的设置 | 当前项目文件值 |
| --- | --- |
| Fixed Frame | `map` |
| 背景与帧率 | RGB `36; 44; 55`，20 FPS |
| 二维地图 | `Live map`，桌面 `/map`（融合模式由转发器接收板端 `/room/fused_map`） |
| 局部代价地图 | `Local obstacle costmap`，透明度 0.45 |
| 激光雷达 | `Laser`，红橙色，点尺寸 0.027 m |
| 小车模型 | `R550`，`/robot/r550.urdf`（包含网格与配色） |
| 深度点云 | `Astra S 3D point cloud`，3 px、Z 轴着色 |
| 三维体素地图 | `OctoMap 3D occupancy`，`/occupied_cells_vis_array` |
| 默认视角 | `3D follow`，Orbit，Target Frame `base_footprint`，距离 3.2 m，Pitch 0.65，Yaw 0.78 |
| 预存视角 | `Top view`、`Follow R550`、`Room` |
| 窗口大小 | 1180 × 800 px |

2026-12-19 核对电脑正在运行的 `r550-live-rviz`，实际进程为 `rviz2 -d /robot/live.rviz`，以及本地 URDF 模型发布器。三个容器内文件 SHA-256 均与本地文件一致，说明实际使用项目配置（`observed-pass`）。不同会话中的地图范围、车体位置、收到的点云和 TF 可能改变画面，手动改变视角也会影响显示；如需恢复统一外观，从同一脚本重新启动。运行中的配置不需在 RViz2 中再次保存。

板端已按[原生导航文档](07-r550-native-navigation.md)运行建图、发布地图和定位后，在电脑 WSL 终端执行以下命令。导航进程自行占用雷达串口，单独预览使用的 `case6-m10p` 容器须先释放串口。启动查看器只订阅数据，无需再次启动传感器或运动节点。

```bash
cd /mnt/d/Github/Ascend310/samples/case6
bash ros2/rviz/run_live.sh HwHiAiUser@192.168.1.116 -i ~/.ssh/ascend310b_ed25519
```

换板时按实际 IP 修改 SSH 目标，确认 WSL 中已配置密钥登录。查看器复用上述桌面镜像，板端需要已有 `~/Ascend310B/samples/case6` 和 ROS 2 Humble。脚本通过 SSH 标准输入临时运行订阅端，使用板端本机域 90 的 Cyclone DDS（`cyclonedds_room.xml`），桌面容器 `r550-live-rviz` 在隔离域 91 内恢复地图、激光、TF、局部代价地图、深度点云及 OctoMap 标记，使用本地 URDF 和 `robot_state_publisher` 发布模型固定变换。此视图独立于域 78 的相机 DDS 预览。

在 RViz2 中检查 Fixed Frame 为 `map`，定位链为 `map → odom_combined → base_footprint`。在 Views 中选择 `Follow R550` 放大并跟随小车，选择 `Room` 查看全屋。车体完整但位置不更新时，检查板端定位链和 SSH 流。关闭窗口可结束查看器，导航进程由板端独立管理。

本地验证（`observed-pass`）使用隔离容器和 60×60 模拟栅格，接收了地图、激光和动态 TF，解析了车体、雷达与相机固定变换。软件渲染曾出现 `active samplers with a different type`，启动脚本为当前 Humble 容器只读挂载 GLSL 4.20 调色板，显式指定两种纹理的采样单元，复测未再出现该报错。实车 SSH 建图联调亦已通过，详见[原生导航记录](07-r550-native-navigation.md)。

## 三维点云与 OctoMap 建图

教学当前使用**板端单套 OctoMap**、电脑 RViz2 显示的标准模式，5 cm 为已验证的自主导航配置，2.5 cm 为最新静止精细建图的实验配置。只需板端运行 `native_room.py --rgbd --depth-width 320 --depth-memory --octomap-resolution 0.025 --check-seconds 120`，电脑继续执行本页统一 `run_live.sh`（标准模式）。`OctoMap 3D occupancy` 订阅同一板端三维地图标记，RViz2 的尺寸和配色无需另外修改；八叉树剪枝可使同一分辨率的地图存在较粗的父节点。完整对照数据见[单分辨率建图实测](14-r550-hybrid-3d-mapping-optimization.md#单分辨率-5-cm-与-25-cm-板端实测对照)。

融合导航会话使用 `--supervised --rgbd` 启动时，地图查看器额外转发 Astra S 的 80×60 XYZ 点云、相机光学坐标固定变换和局部代价地图。RViz2 默认采用三维跟随视角，仍可在 Views 中选择俯视图。桌面点云转发上限 4 Hz，实测 3.71 Hz，板端避障点云采集频率独立。

SLAM Toolbox 提供二维地图和小车定位，OctoMap 使用同一定位将深度点云积累成三维体素占用地图。正式配置使用昇腾 310B 板端 [OctoMap 官方 ROS 包](https://github.com/OctoMap/octomap_mapping) 进行三维建图，计算与导航共享板端域 90。电脑端 Docker 订阅板端地图标记并负责 RViz2 显示。

```bash
# 开发板首次安装系统 ROS 包
sudo apt-get install --no-install-recommends ros-humble-octomap-server ros-humble-topic-tools
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
python -Bu ros2/src/ascend_r550_navigation/native_room.py --supervised --rgbd
```

```bash
# 电脑 WSL，仅启动显示端
cd /mnt/d/Github/Ascend310/samples/case6
bash ros2/rviz/run_live.sh HwHiAiUser@192.168.1.100 -i ~/.ssh/ascend310b_ed25519
```

三维地图使用 `map` 坐标系、5 cm 体素、2 m 深度测距上限。板端使用 ROS 2 topic_tools 将深度点云的三维建图支路限制到 4 Hz，Nav2 和 Collision Monitor 订阅原始点云话题。OctoMap 发布 `/occupied_cells_vis_array`，SSH 转发器以最高 1 Hz 传至桌面，RViz2 的 `OctoMap 3D occupancy` 显示累计障碍体素，`Astra S 3D point cloud` 显示实时点。两者可以独立开关。相机只朝前且安装较低，三维地图覆盖取决于相机视场和实际运动轨迹。会话停止时，板端自动保存 `final.bt`。需要保存运行中的快照时，在开发板另一终端进入相应会话报告目录执行：

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=90 ROS_LOCALHOST_ONLY=1
ros2 run octomap_server octomap_saver_node --ros-args -p octomap_path:="$PWD/snapshot.bt"
```

2026-12-19 曾在桌面验证 OctoMap 2.3.1，历史地图保留于本地 `samples/case6/docs/evidence/3d-maps/room_desktop_final.bt`。随后在 8T 板通过 APT 安装 OctoMap 与 topic_tools，共新增 8 个包，0 个升级、0 个移除。板端禁用电机验证会话 `20261219-123313-native-check` 的 OctoMap 节流支路实测约 3.7 Hz，自动保存 `final.bt` 时收到了 1334 节点地图。实车融合自主探索会话 `20261219-123424-native` 已启动，板端保存 `snapshot.bt` 时为 3911 个树节点、5 cm 分辨率。桌面域 91 中 RViz2 确认订阅板端标记话题，实际收到非空体素数组，进程列表只有转发器、机器人模型及 RViz2 等显示端节点（`observed-pass`）。完整房间的三维覆盖仍需继续验证。
