# R550 的 Orbbec Astra S RGB-D 深度相机

## 深度相机备选型号与接入条件

以下型号覆盖常见深度测量技术。所列数据为厂家规格，不同分辨率、光照、物体反射率和运行模式可能改变有效测距范围。除 Astra S 外，本案例尚未进行其余型号的 310B 实车兼容性测试。

- **Orbbec Astra S**。结构光，0.4～2 m，640×480@30 FPS，USB 2.0。使用 OpenNI2、`astra_camera` 接入。室内近距测量。本案例已实测 [厂商规格](https://www.orbbec.com/products/structured-light-camera/astra-series/)。
- **Orbbec Gemini 2**。主动红外双目，0.15～10 m，1280×800@30 FPS，含 IMU，USB 3.0。使用 Orbbec SDK、[OrbbecSDK_ROS2](https://github.com/orbbec/OrbbecSDK_ROS2) 接入。室内外过渡场景、机器人障碍感知 [厂商规格](https://www.orbbec.com/products/structured-light-camera/gemini-2/)。
- **RealSense D435i**。主动双目，约 0.2 m 至超过 3 m，最高 1280×720，含 IMU。使用 librealsense、[realsense2_camera](https://github.com/IntelRealSense/realsense-ros) 接入。近中距离 RGB-D 定位、视觉与 IMU 融合 [厂商规格](https://www.realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf)。
- **RealSense D455**。较大基线的主动双目，约 0.4 m 至超过 6 m，最高 1280×720，含 IMU。使用 librealsense、[realsense2_camera](https://github.com/IntelRealSense/realsense-ros) 接入。较远距离测量和三维感知 [厂商规格](https://www.realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf)。
- **Orbbec Femto Bolt**。ToF，多模式约 0.25～5.46 m；640×576@30 FPS 或 1024×1024@15 FPS，USB 3.2。使用 Orbbec SDK、`OrbbecSDK_ROS2` 接入。比较 ToF 与双目深度、宽视野室内感知 [厂商规格](https://www.orbbec.com/products/tof-camera/femto-bolt/)。
- **Luxonis OAK-D Lite**。被动双目，含设备侧 RVC2 视觉处理器，可输出立体深度，USB 2/3。使用 DepthAI、[depthai_ros_driver](https://github.com/luxonis/depthai-ros) 接入。对比相机侧视觉计算与昇腾板端计算 [厂商规格](https://docs.luxonis.com/hardware/products/oak-d-lite)。

选型时还应核对近距离盲区、视场、功耗、供电、USB 带宽和 ROS 2 Humble 驱动版本。不同相机的 Linux ARM64 SDK 与固件适配条件可能不同。后续接入其他型号时，可复用 RGB、深度、`CameraInfo`、`PointCloud2` 和 TF 的测量流程，并在昇腾 310B 上分别验证相机采集和 NPU 推理。

## Astra S 实测与接入记录

本轮 单分辨率建图教学对照使用同一 Astra S 320×240、80×60 导航点云。5 cm 与 2.5 cm OctoMap 的相机预览点云分别实测 29.78 Hz 和 29.80 Hz、导航点云分别为 6.99 Hz 和 6.95 Hz，每帧点云载荷均为 76800 B。改变的是板端体素尺寸，相机采集和点云降采样配置保持一致。教学精细建图采用 2.5 cm 实验配置，实车移动任务的已验证基线为 5 cm；完整资源和地图数据见[单分辨率实测](14-r550-hybrid-3d-mapping-optimization.md#单分辨率-5-cm-与-25-cm-板端实测对照)。

## 新 8T 的 USB 直连与避障复测计划

本轮测试中，现场发现小车侧面或车轮碰到约 10 cm 高的门槛。当前已停止运动。用户决定下一轮将 Astra S 直接插入香橙派 AIpro 8T 开发板的 USB 接口，避开车载 USB 扩展坞的共享传输路径。

本轮 `lsusb -t` 显示 Astra S 与两个 CDC ACM 串口同处 USB Bus 05、480 Mbit/s Hub。此前融合避障在 640×480@30 Hz 深度采集时出现 `stale_feedback`，改为 320×240@30 Hz 后，禁用电机验证中里程计 230 条反馈的最大接收间隔为 52 ms。共享 Hub 的传输与调度竞争是待验证原因，不能仅凭一次超时认定 USB 硬件故障。

在门槛前静止测试还发现 Astra 驱动在 320×240 深度模式下仍使用 640×480 的内参，`fx=fy=570.342`、`cx=319.5`、`cy=239.5`，导致地面附近点错误投影到车体左上方。查看驱动 `getIRCameraInfo()` 后确认深度内参基于红外流的分辨率，即使 IR 流关闭也读取其宽高。已在 [preview.launch.py](../ros2/astra_preview/preview.launch.py) 将 IR 分辨率参数与深度分辨率同步，保持 IR 不出流。复测 `fx=fy=285.171`、`cx=159.5`、`cy=119.5`，前方点云恢复正常几何分布（`observed-pass`）。门槛区域 80×60 点云内有 101 个高度达到 4 cm 的点，但本次所选代价地图帧仍未记录相应致命标记，低障碍物标记及侧向覆盖仍需验收。

换接 USB 后按以下顺序复测：

1. 使用 `lsusb -t`、`lsusb -d 2bc5:0402` 和串口设备的 sysfs 路径，核对相机与控制板串口的真实 USB 拓扑及连接速率。
2. 保持电机禁用，分别验证 640×480@30 Hz 和 320×240@30 Hz 的深度采集、实际 CameraInfo 内参、点云坐标与门槛高度。
3. 同时运行 Nav2、SLAM Toolbox、OctoMap 和相机，在同等采样窗口复测 CPU、内存、深度点云、里程计与速度指令的更新频率和间隔。
4. 比较门槛在原始深度、预览点云、局部及全局代价地图中的表现，并检查车身侧向和后退路径的感知盲区。只有静止障碍标记及避障验证通过后才恢复运动。

本轮记录和实车文件位于板端 `docs/evidence/8T/driver/nav/`，其中 `threshold-front-raw.json`、`threshold-front-corrected.json` 保存修正前后的实测统计。门槛事件与待验证项见[问题台账](10-troubleshooting.md)。

### USB 直连后的 640×480 静止验收

本轮 新一轮接线后，Astra S 枚举到独立 USB Bus 07、480 Mbit/s，底盘与 M10P 仍位于 USB Bus 05 的扩展 Hub。重启导致旧设备别名消失，已按 USB 序列号部署 [99-wheeltec-r550.rules](../ros2/src/ascend_r550_driver/config/99-wheeltec-r550.rules)，恢复 `/dev/wheeltec_controller` 和 `/dev/wheeltec_lidar`。融合导航默认使用 640×480@30 Hz，亦可明确指定 `--depth-width 320`。两个模式均将 IR 参数与深度尺寸同步。

会话 `run-012-native-check` 在禁用电机状态运行 Nav2、SLAM Toolbox、OctoMap、相机与桌面地图显示，30.1 秒监测如下。

| 指标 | 观测值 |
| --- | ---: |
| CPU（可用通用核 0–2）平均 / 峰值 | 51.68% / 89.51% |
| 平均使用内存 / 最少可用内存 | 1814.5 / 5726.3 MiB |
| 深度点云（80×60） | 29.198 Hz |
| OctoMap 输入 / 输出 | 3.692 / 3.693 Hz |
| 激光扫描 / 里程计 | 12.001 / 19.927 Hz |
| 原始深度图独立短时订阅 | 25.427 Hz（54 条接收） |

驱动日志确认设备协商为 640×480@30 Hz，有效串口反馈 1771 帧，校验错误和帧尾错误均为 0。上述话题频率为低优先级采样进程的接收统计，里程计最大接收间隔 456 ms，包含观察进程调度和启动阶段间断，尚不能作为驱动自身反馈时限通过的证据。全程未向电机写非零指令。

用户在车前约 80 cm 放置与雷达相近高度的箱体。20 帧中选取障碍标记最完整的一帧，CameraInfo 为 `fx=fy=570.342`、`cx=319.5`、`cy=239.5`，与 640×480 尺寸一致。箱体附近 609 个深度点投影至局部代价地图的 21 个致命占用格（`observed-pass`）。该测试验证前向箱体感知，门槛位置变化后的独立复测与侧向避障仍待验证。原始 JSON 位于板端 `docs/evidence/8T/driver/nav/profile-640-direct-usb.json` 与 `box-640-direct-usb.json`。

为研究离开前向视场后保留已观测低矮障碍，尝试在局部代价地图增加 OctoMap 的高度过滤投影层。禁用电机的会话 `run-013-native-check` 在节点启动期间 SSH 与 ICMP 同时中断，未取得有效门槛标记数据，也未确认失联根因。本地已回退该实验配置，恢复到前一轮通过箱体测试的融合配置。板卡恢复后先同步已验收配置，再测试实际门槛；投影记忆层需独立验证负载及误占用。

### 重启后实际门槛静止验收

重新开机后，SSH 恢复连接（无线 MAC `网卡-02`）。根文件系统正常读写，空闲内存约 6 GiB，未发现 ext4 错误。系统未保存上次启动的 journal，pstore 为空，失联会话日志截断；本次启动有 APEI 可恢复硬件告警，尚无证据将其与失联直接关联。原有 CANN 的 ACL 导入与 `ascend` 环境 Python 3.9.25 复查正常。

在用户确认车与门槛相对位置未改变后，仅启动相机、雷达、固定 TF 和 Nav2 局部代价地图，底盘驱动未启动。相机保持 USB Bus 07 直连，640×480@30 Hz 深度模式，80×60 导航点云，深度障碍层最低高度为 0.04 m，独立于雷达障碍层。

| 指标 | 静止门槛实测 |
| --- | ---: |
| 原始深度尺寸、焦距 | 640×480，570.342 px |
| 主点 | (319.5, 239.5) |
| 有效原始深度点 / 点云点 | 133487 / 3177 |
| 轮轴前方 0.95–1.00 m、横向 ±0.18 m 范围内，点云高度 ≥4 cm 的点 | 91 |
| 门槛区域深度障碍点 / 对应致命障碍点 | 166 / 166 |
| 对应局部代价地图致命障碍格 | 20 |

数据取自 20 帧中致命标记最完整的一帧。门槛区域统计为轮轴前方 0.65–1.25 m、横向 ±0.30 m、高度 0.04–0.35 m；近处点主要在轮轴前约 0.96 m，即距前置镜头约 0.75 m。实际前向识别和 Nav2 局部代价地图标记为 `observed-pass`，该统计不能替代侧向动态避障验收。原始证据保存在板端 `docs/evidence/8T/driver/nav/run-014-threshold-static/threshold.json`。

针对相机转向后低障碍离开视场的情况，独立测试 OctoMap 投影和 Nav2 原生 `StaticLayer`。OctoMap 以 1 Hz 接收降采样点云，体素分辨率 0.05 m，投影高度范围 0.05–1.0 m，传感器最大建图距离 2.0 m。局部代价地图通过 `use_maximum: true` 与其他障碍层合并。

| 独立测试 | 门槛区域致命标记 |
| --- | ---: |
| OctoMap 二维投影 | 165/165 点，12 格 |
| 停止 OctoMap 点云输入并等待 8 秒后的投影 | 165/165 点，12 格 |
| 停止 OctoMap 输入、禁用实时深度障碍层后，新启动 Nav2 局部代价地图 | 165/165 点，20 格 |

证据文件分别为同一报告目录中的 `projection.json`、`projection_retained.json`、`memory_costmap.json`。三个试验均保持车身静止，验证历史投影可进入 Nav2 局部代价地图（`observed-pass`）。未真实旋转车身；尚未观测的侧后方门槛仍可能超出相机视场。正式融合配置保留实时深度障碍层；可选 `--rgbd --depth-memory` 加载 [depth_memory.yaml](../ros2/src/ascend_r550_navigation/config/depth_memory.yaml) 并使用上述 1 Hz 投影配置。

随后启动完整融合链路的禁用电机检查 `run-015-native-check`。OctoMap 输出正常，planner、controller、behavior、velocity smoother、collision monitor、BT navigator 的生命周期激活均成功，但之后 SSH 再次关闭并超时，ICMP 也未响应，未取得完整链路的门槛采样或稳定性结果（`observed-fail`）。可选障碍记忆模式在正式全链路上暂未验收，不应作为本轮连续实车探索通过的证据。发生失联时未开启电机使能。需要通过串口控制台或重启后的持久化内核日志区分系统死机和无线网络故障，不能单凭 SSH 中断确认根因。

### 完整融合失联的资源与无线链路复查

同一块 310B4 / 8T 重启后，MAC `网卡-02`，本次启动 ID `<启动标识>`。UART 调试转接线未连接电脑，先通过 SSH 排查。`journalctl --list-boots` 仅列出本次启动，pstore 为空。当前内核在开机 55.62 s 时报告 Realtek `8821cu` 的 `rtw_join_done_chk_ch` 警告，Wi-Fi 关联信号为 −76 至 −77 dBm；检查发现开发板天线有破损。该信息支持无线链路不稳定的假设，但没有串口或独立有线连接证实失联后的系统状态。

空闲时 `/proc/loadavg` 约 15，`vmstat` 即时 CPU idle 为 99–100%，约 17 个内核线程处于 D 状态，因此不直接用 load average 评估 ROS 2 的 CPU 压力。NPU 温度为 43 ℃，Health 为 Alarm；开机时仍有 APEI/RAS 0x50e 和 LPM 告警。根分区使用率 51%，可用内存约 6 GiB。

使用 `--rgbd --check-seconds 25` 启动正式的基础融合链路，保留 640×480 深度采集、80×60 点云、Nav2、SLAM Toolbox 和 4 Hz OctoMap 输入，未启用可选障碍记忆层或电机。会话 `run-016-native-check` 从控制器启动起取得 34 组约 1 秒间隔的资源数据。

| 指标 | 实测值 |
| --- | ---: |
| 整机 CPU 平均 / 峰值 | 32.6% / 63.6% |
| 最少可用内存 | 5796.3 MiB |
| 失联前最后记录 CPU / 可用内存 | 27.7% / 5796.4 MiB |
| Astra 相机进程平均 CPU / 峰值 RSS | 26.6% / 99.4 MiB |
| Nav2 planner 平均 CPU / 峰值 RSS | 11.9% / 44.3 MiB |
| Nav2 controller 平均 CPU / 峰值 RSS | 8.5% / 39.3 MiB |
| OctoMap 平均 CPU / 峰值 RSS | 6.6% / 57.1 MiB |
| Collision Monitor 平均 CPU / 峰值 RSS | 6.4% / 32.9 MiB |
| SLAM Toolbox 平均 CPU / 峰值 RSS | 4.0% / 40.0 MiB |
| 底盘反馈进程平均 CPU / 峰值 RSS | 4.4% / 26.1 MiB |
| explore_lite 平均 CPU / 峰值 RSS | 4.1% / 31.4 MiB |

整机 CPU 分母为系统全部在线逻辑核，进程 CPU 以单核 100% 计算，RSS 是进程驻留内存，包含共享页。所有 Nav2 生命周期成功激活，速度话题的发布/订阅链路通过检查，explore_lite 已在禁用电机模式输出规划指令。之后 SSH 与 ICMP 再次失联，采样和内核日志流同时中断，没有捕获失联瞬间新增的内核告警。本次数据未显示 CPU 或内存耗尽；基础融合链路也出现失联，故暂时不能将故障归因于可选 OctoMap 障碍记忆层。完整稳定性验收为 `observed-fail`。下一轮使用完好天线或独立有线连接，在相同负载下比较信号、启动 ID、连续采样及节点正常退出记录。原有 CANN、conda 均未安装或升级软件包。

### 更换开发板后的网络识别

保留原系统并更换香橙派 AIpro 8T 硬件后，局域网发现新无线 MAC `网卡-03`，DHCP 地址重新分配，有线 MAC `网卡-11`。SSH 免密登录成功，主机名 <开发板主机名>，NPU 型号为 310B4，`~/Ascend310B/samples/case6` 存在。刚开机的 Wi-Fi 连接为 5 GHz（5180 MHz），信号 −50 dBm，协商发送速率 434 Mbit/s。旧板的 MAC 为 `网卡-02`。新硬件上的完整导航运行稳定性仍需独立复测。

### 新板完整融合导航复测

新板启动 ID `<启动标识>`，Astra S 直连 USB Bus 05，雷达与底盘在 Bus 07，仍是独立控制器。加载原 CANN 环境后 Python 3.9.25 成功导入原 `acl.so`，未修改软件依赖。两个禁用电机的完整导航会话均运行正常并保存二维地图和 OctoMap，SSH 未失联，启动 ID 保持一致，Wi-Fi 为 −46 至 −49 dBm。

| 指标 | 首轮 75 秒探索 | 调整 CPU 亲和性后的 45 秒探索 |
| --- | ---: | ---: |
| 整机 CPU 平均 / 峰值 | 63.3% / 75.3% | 67.3% / 75.3% |
| 最少可用内存 | 5743.8 MiB | 5784.7 MiB |
| 资源样本数（含探索进程） | 59 | 33 |
| 局部代价地图深度输入更新告警数 | 41 | 10 |
| EKF 更新频率告警数 | 143 | 17 |
| 底盘非零帧 | 0 | 0 |

首轮同时进行原始深度采样，两个窗口负载有所不同，不能单凭 CPU 平均值判定亲和性优化效果。保留底盘进程固定在一个核心，其他 ROS 节点允许使用全部可用核心。第二轮 25 秒轻量订阅实测点云 27.97 Hz（最大接收间隔 171.3 ms）、雷达 12.17 Hz（158.5 ms）、IMU 20.11 Hz（145.0 ms）、融合里程计 20.05 Hz（173.8 ms）、局部代价地图 3.05 Hz、OctoMap 1.13 Hz。246 条底盘使能状态均为 false。

完整融合运行期间，640×480 深度原图几何正确，门槛区域 162/162 个障碍点对应局部代价地图的 23 个致命格（`observed-pass`）。首轮保存地图后 SLAM Toolbox 退出时出现 ROS 上下文错误（-6）；第二轮在退出前先停雷达，SLAM 正常退出，但 OctoMap 在保存完成后退出段错误（-11）。随后将 OctoMap 的点云输入在保存前停止。一次实车启动在使能前遇到 planner 生命周期服务发现超时，程序已正常保存和退出；将服务发现等待从 5 秒调整至 20 秒。第二次实车启动因用户提示开发板安装高度变化，在使能前停止，先复查雷达遮挡。动态避障与连续三维探索尚未完成验收。

证据目录位于板端 `docs/evidence/8T/driver/nav/run-017-newboard-stability`、`run-018-newboard-affinity`，以及对应 `*-native-check` 会话。

### 激光雷达与深度相机融合自主探索策略审查

新板 640×480 实车会话 `run-023-native` 启用程序后出现 `depth cloud timeout`，在首个非零电机帧之前退出并保存 OctoMap。Astra S 原厂 `get_depth_supported_video_modes` 返回 `160x120@30`、`320x240@30`、`640x480@30`、`1280x1024@7`，不含 640×480@15。后续实车使用 320×240@30、与 IR 同步的内参及 4 倍抽样，继续提供 80×60 点云；会话 `run-024-native` 自主输出非零速度，桌面 `r550-live-rviz` 容器收到地图与点云，TF 显示实际位姿变化。117 组探索期资源样本表明整机 CPU 平均 63.1%、峰值 75.0%，最少可用内存 5739.2 MiB。地图快照中已知面积约 35 m²，但不能据此判定整个房间探索完成。

审查时运行日志已记录 3 次 Nav2 目标成功、10 次 explore_lite 进度超时取消，另有 25 次全局规划找不到有效路径（采样时点较早）。Collision Monitor 曾触发 16 次方向相关减速，320 模式局部深度输入未出现上一轮的更新超时告警。这些结果支持融合感知能够工作，当前瓶颈主要在探索目标可达性和运动执行策略，还未完成已知门槛动态避障验收。

| 当前配置 | 审查结论与后续修改方向 |
| --- | --- |
| SLAM Toolbox 保持 2D 激光建图，深度点云用于全局和局部独立障碍层，OctoMap 在板端保存三维地图 | 架构合理，应保留。有效高度下限 0.04 m 已获前向门槛静止证据，不随意提高。 |
| explore_lite 边界搜索使用 `/map` | 激光 SLAM 地图不能表示低于扫描平面的门槛；目标选择应结合融合后的可达性及已观测低障碍，保持 SLAM 的未知空间语义。 |
| OctoMap 投影记忆只进入局部代价地图 | 低障碍离开相机视野后，局部仍能避让，但全局规划缺少长期障碍记忆。应验证与全局地图范围一致的融合投影，再让全局规划及探索使用；不得直接用未经对齐的投影替代 SLAM 地图。 |
| Smac Hybrid-A* 使用 REEDS_SHEPP、最小转弯半径 0.40 m、倒车惩罚 10，RPP 不原地转向 | 该组合有利于避免底盘原地转向超调，但会增加小房间的路径可达性限制。当前角速度上限 0.09 rad/s，在 0.05 m/s 时对应约 0.56 m 的转弯半径。应按实测可执行曲率和制动数据重新匹配规划器与速度平滑参数。 |
| explore_lite 具有 30 秒位移进度超时；Nav2 行为树同时具有规划恢复、控制恢复、等待与倒车 | 目前探索层可能在行为树恢复结束前取消有效目标。将目标失败及恢复状态交给 Nav2 后，再由 explore_lite 按实际失败结果选择其他前沿，避免重复判定。 |
| Humble Collision Monitor 配置深度源超时 0.35 s | Humble 源码的 `PointCloud::getData()` 在源数据过期时提前返回，`CollisionMonitor::process()` 不会仅因该源缺失而停止。必须保留独立深度源健康判定，不能直接依赖新版本 Nav2 的失联停车语义。参考 [Humble PointCloud](https://github.com/ros-navigation/navigation2/blob/humble/nav2_collision_monitor/src/pointcloud.cpp) 和 [Humble CollisionMonitor](https://github.com/ros-navigation/navigation2/blob/humble/nav2_collision_monitor/src/collision_monitor_node.cpp)。 |

本轮实车运行期间未修改正在使用的导航参数。策略审查以实际日志和当前配置为依据，潜在优化项需完成独立验证后部署。

### 融合地图与导航策略改造验收

本轮测试中，根据策略审查，将 SLAM Toolbox 的 `/map` 与 OctoMap 的 `/projected_map` 在同一 `map` 坐标系下合并，输出 `/room/fused_map`。以激光地图尺寸和分辨率为基准，按真实空间重叠范围将 0.05 m OctoMap 占用体素投影到 SLAM 的 0.04 m 栅格。保留原始 SLAM 占用和未知格语义，OctoMap 已确认的障碍可以将原自由格或未知格标为占用。全局 `StaticLayer` 和 explore_lite 订阅同一份融合地图，局部代价地图仍保留实时激光、实时深度和独立记忆层。RViz2 主地图优先显示融合地图。

修改 `room_explorer.patch`，移除探索层重复的 30 秒位移超时取消，让 Nav2 的进度检查器和行为树恢复完成后再返回导航动作结果。Smac Hybrid-A* 倒车惩罚从 10.0 降至 3.0，最小转弯半径从 0.40 m 调为 0.35 m；RPP 前视距离从 0.70 m 调为 0.55 m，在小曲率半径时减速。现有驱动的 0.09 rad/s 导航上限保留，0.03 m/s 的弧线速度对应 0.35 m 半径所需角速度约 0.086 rad/s。

| 验证项 | 结果 |
| --- | --- |
| 本地合并回归 | 不同分辨率、边界裁剪、占用保留及坐标系校验通过 |
| explore_lite 板端单任务构建 | 2 分 34 秒，成功 |
| 新板融合地图禁用电机检查 | 原始网格 46170 格，OctoMap 新增 185 占用格，185 格均进入全局致命代价；原 SLAM 障碍全部保留 |
| 地图订阅端 | `explore_node`、`global_costmap` 均订阅 `/room/fused_map` |
| 关闭过程 | 底盘发送零速，二维原始地图、融合地图、OctoMap 均保存，进程退出码 0 |

证据目录为板端 `docs/evidence/8T/driver/nav/run-025-fusion-explorer-build`、`run-026-fused-map-check`。上一轮实车地图在 `run-024-native` 保存，已知面积约 37.6 m²；本轮重新启动 SLAM 会话，从当前位姿重新构建地图，未将旧栅格直接拼接到新坐标系。

首轮实车会话 `run-027-native` 在非零指令前撤销使能，未确认是底盘状态变化还是状态心跳延迟。随后将实时状态订阅队列设为只保留最新消息、避免重复发布内容与几何均未变化的融合地图，并分开记录底盘主动禁用与状态心跳超时。第二轮在 Nav2 已建立连接后再启用桌面显示，实车自主运动启动成功，运行报告 `run-028-fusion-autonomy`，对应地图目录 `run-029-native`。CANN 与 conda 环境未修改。

第二轮累计完成 10 个 Nav2 导航目标，2 个目标在 Nav2 恢复流程结束后返回失败，explore_lite 原有 30 秒超时取消次数为 0。保存的融合地图分辨率 0.04 m，已知 32246 格（约 51.6 m²），其中自由 25203 格、占用 7043 格。保存 `final.pgm`、`final.yaml`、`final_fused.pgm`、`final_fused.yaml`、`final.bt`、`room_graph.data`、`room_graph.posegraph`，并备份到本地同名 `docs/evidence/8T/driver/nav/run-029-native/`；四个主要数据文件的 SHA-256 与板端一致。部分已成功到达的前沿发生往返重复，随后增加相同前沿二次成功观测后的延后选择逻辑并单任务编译完成。该新版本曾在使能前出现深度超时，尚未完成实车验收。整个房间覆盖程度和动态门槛绕行仍不能仅凭地图面积判定。

用户决定将教学任务缩小到启动点周围几米，探索结束后返回起点。为此新增 `--explore-radius` 参数，在原始 SLAM 和融合地图之外发布独立的 `/room/exploration_map`，以启动时 TF 位姿为圆心、选定半径为虚拟边界，同时供全局代价地图和探索节点使用。保存的 `final_fused.pgm` 不包含虚拟围栏。探索完成或无可选前沿后，程序等待现有 Nav2 动作取消并发送启动位姿的新 `NavigateToPose` 目标；仅当 Nav2 返回成功时记录 `returned to start`。默认不限制探索范围，教学使用 `--explore-radius 2.0`。

教学目标范围调整至 5 m。会话 `run-030-native` 完成 9 次探索目标，最终保存的融合地图为 268×274 格，已知 26665 格（约 42.7 m²），占用 5824 格，自由 20841 格；5 次导航目标失败包含最后的返航。结束探索时 Nav2 位姿约 (-1.02, 1.39) m，返航目标 `(0, 0)`。SmacPlannerHybrid 报 `Starting point in lethal space! Cannot create feasible plan.`，Nav2 的合法恢复动作完成等待后，倒车碰撞检测拒绝执行，最终返航失败。保留 `final.pgm`、`final_fused.pgm`、`final.bt` 等文件到板端并同步本地报告目录。本次不作为完整教学工作流验收。

### Nav2 原生足迹清除与局部体素层改造

核查板端 Nav2 Humble 的 `nav2_costmap_2d`、`nav2_smac_planner` 与 `nav2_behaviors` 均为 1.1.20。本次返航失败发生在 SmacPlannerHybrid 的起点合法性检查；停靠点附近的原始 SLAM 占用格约距轮轴 0.229 m，融合占用格约距轮轴 0.193 m。单凭历史占用地图不能确认它们是外部实物、定位误差还是历史感知残留。

依据 [Humble StaticLayer 源码](https://api.nav2.org/nav2-humble/html/static__layer_8cpp_source.html)、[Humble VoxelLayer](https://api.nav2.org/nav2-humble/html/classnav2__costmap__2d_1_1VoxelLayer.html) 和 [Smac 起点检查](https://api.nav2.org/nav2-humble/html/a__star_8cpp_source.html)，在全局 `StaticLayer` 内启用原生 `footprint_clearing_enabled`，仅由代价地图处理当前机器人足迹内的历史占用。SLAM 原始地图、融合地图及 OctoMap 输出仍原样保存，全局实时激光和深度障碍层继续参与规划。局部区域改用 Nav2 原生 rolling VoxelLayer，以 odom 坐标处理三维观测、射线清除和足迹更新，避免 Humble 的跨坐标系滚动静态层直接清除错误位置。体素高度分辨率 0.0625 m、16 层，对应 1.0 m 高度窗口，保留 0.04 m 最低障碍高度及现有碰撞监控、反馈保护和恢复行为。

板端禁用电机回归会话 `run-031-native-check` 成功激活全部 Nav2 服务，产生探索规划指令，实际底盘非零帧数为 0。原始地图、融合地图及 OctoMap 全部保存，程序退出码为 0（`observed-pass`）。后续教学任务设为 5 m、最多五个成功探索目标，新增 Cyclone DDS 及 CPU 调度优化。最新实车状态与复测方法见[融合自主探索、三维建图与返航](13-r550-fused-navigation-handoff.md)。完整流程验收后补充教材结果。

## 从新开发板复现

以下步骤适用于本案例已经实测的 Orbbec Astra S（USB `2bc5:0402`）、ARM64 Ubuntu 22.04、ROS 2 Humble。对另一块 310B 板先核对系统、设备型号和网络，之后使用同一驱动提交与配置重新验收。该相机的 USB 设备、驱动、RGB-D 话题和 DDS 传输属于独立层次。只完成软件安装不能证明实际采集通过。

### 环境和设备核对

通过串口或 SSH 登录新板，登记有线及无线 MAC，以 MAC 识别 DHCP 地址。先检查 Ubuntu、架构、磁盘空间、设备供电和 USB 枚举：

```bash
hostname
ip -4 addr
ip route
cat /sys/class/net/eth0/address
cat /sys/class/net/wlan0/address
cat /etc/os-release
uname -m
df -h /
lsusb -d 2bc5:0402
lsusb -t
npu-smi info
```

预期为 `aarch64`、Ubuntu 22.04，USB 列表出现 `ASTRA S`，USB 拓扑显示 480 Mbps。若 USB 设备缺失，检查底盘供电、USB 线及 Hub，先恢复枚举。USB 枚举成功但 SDK 报访问拒绝时，再检查设备权限。

本案例 ROS 2 使用 Ubuntu 系统 Python 3.10。可在独立进程中复查现有 CANN 和 conda，记录原环境的基线，再退出该 shell：

```bash
bash --noprofile --norc
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
source /usr/local/Ascend/ascend-toolkit/set_env.sh
PYTHONNOUSERSITE=1 python -c 'import sys,acl; print(sys.version, acl.__file__)'
grep -m 1 toolkit_installed_version /usr/local/Ascend/ascend-toolkit/latest/version.cfg
exit
```

新板如果使用其他安装路径，以实际路径为准。本次使用 310B4 / 8T、CANN 8.0.0、Python 3.9.25 的 `ascend` 环境。ROS 2 安装和构建使用系统 APT、`/usr/bin/python3` 及独立 ROS 工作空间，启动时无需激活 conda 或加载 CANN。

### 安装 ROS 2 Humble 和系统依赖

已经存在 `/opt/ros/humble/setup.bash` 的开发板可先运行 `ros2 pkg prefix rclcpp` 验证安装，再按需安装相机依赖。全新 Jammy 板可采用 [ROS 2 Humble Ubuntu 二进制包安装说明](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) 中的 APT 路径。以下为本次在国内网络实测的镜像配置，已有有效 ROS 源时沿用该源，避免重复登记：

```bash
CASE="$HOME/Ascend310B/samples/case6"
mkdir -p "$CASE/third_party/ros-apt"
cd "$CASE/third_party/ros-apt"
curl -fL -O https://github.com/ros-infrastructure/ros-apt-source/releases/download/1.3.0/ros2-apt-source_1.3.0.jammy_all.deb
dpkg-deb -x ros2-apt-source_1.3.0.jammy_all.deb inspect
sudo install -m 0644 inspect/usr/share/keyrings/ros2-archive-keyring.gpg \
  /usr/share/keyrings/ros2-archive-keyring.gpg
printf '%s\n' 'deb [arch=arm64 signed-by=/usr/share/keyrings/ros2-archive-keyring.gpg] https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu jammy main' | \
  sudo tee /etc/apt/sources.list.d/ros2.list
sudo apt-get update
apt-get -s install --no-install-recommends ros-humble-ros-base
sudo apt-get install --no-install-recommends ros-humble-ros-base
```

检查模拟安装列表，保持已有 CANN 软件栈和 conda 包不变。不要为相机运行系统全量升级。安装驱动及预览所需依赖：

```bash
sudo apt-get install --no-install-recommends \
  git build-essential python3-colcon-common-extensions \
  libuvc-dev libgoogle-glog-dev libopencv-dev nlohmann-json3-dev \
  ros-humble-magic-enum ros-humble-camera-info-manager \
  ros-humble-cv-bridge ros-humble-image-geometry ros-humble-image-publisher \
  ros-humble-image-transport ros-humble-tf2-eigen ros-humble-tf2-sensor-msgs
```

DDS 和预览优化还需要：

```bash
apt-get -s install --no-install-recommends \
  ros-humble-rmw-cyclonedds-cpp ros-humble-compressed-image-transport \
  ros-humble-compressed-depth-image-transport
sudo apt-get install --no-install-recommends \
  ros-humble-rmw-cyclonedds-cpp ros-humble-compressed-image-transport \
  ros-humble-compressed-depth-image-transport \
  ros-humble-image-proc ros-humble-depth-image-proc
```

若模拟显示 `libattr1` 将被升级，可查询 `apt-cache policy libattr1 libattr1-dev`，选择与已安装 `libattr1` 匹配的开发包版本。本次板卡采用 `libattr1-dev=1:2.5.1-1build1`，避免了升级其他系统包。其他板卡按实际版本求解。

验收 ROS 2 基础通信，在两个独立的系统 shell 中分别运行：

```bash
source /opt/ros/humble/setup.bash
ros2 topic echo /case6_install_smoke std_msgs/msg/String --once
```

```bash
source /opt/ros/humble/setup.bash
ros2 topic pub --once /case6_install_smoke std_msgs/msg/String '{data: humble_ok}'
```

接收端输出 `data: humble_ok` 后，再进入相机驱动安装。

### 获取固定版本 Astra S 驱动和验证 OpenNI2

本次使用 [ar-robotics/ros2_astra_camera](https://github.com/ar-robotics/ros2_astra_camera) 的 Ubuntu 22.04 / ROS 2 Humble 社区驱动，固定源码提交为 `4589ff05de252d3f15cfceea16df678daad7c922`。Astra S 采用厂商自定义 USB 图像接口，OpenCV 的普通 UVC 设备节点无法直接取出该相机的 RGB-D 图像。选择包含匹配 ARM64 OpenNI2 和 Orbbec 插件的版本。

```bash
CASE="$HOME/Ascend310B/samples/case6"
VENDOR="$CASE/third_party/ros2_astra_camera"
mkdir -p "$CASE/third_party"
git clone https://github.com/ar-robotics/ros2_astra_camera.git "$VENDOR"
git -C "$VENDOR" checkout --detach 4589ff05de252d3f15cfceea16df678daad7c922
git -C "$VENDOR" rev-parse HEAD
SDK="$VENDOR/astra/src/astra_camera/openni2_redist/arm64"
file "$SDK/libOpenNI2.so" "$SDK/OpenNI2/Drivers/liborbbec.so"
sha256sum "$SDK/libOpenNI2.so" "$SDK/OpenNI2/Drivers/liborbbec.so"
ldd "$SDK/libOpenNI2.so"
ldd "$SDK/OpenNI2/Drivers/liborbbec.so"
```

两项相机动态库的实测 SHA-256：

| 文件 | SHA-256 |
| --- | --- |
| `libOpenNI2.so` | `d7231df09a6a242990507fce4eb75329a67c8f298bd8f110baa8dddc344f6bda` |
| `OpenNI2/Drivers/liborbbec.so` | `b6511b00891360bda20f452847db5f25d67d588597bad5991a9756ef5dffa95b` |

两项均应为 AArch64 ELF，`ldd` 无 `not found`。本次将 ARM64 SDK 离线部署到 `third_party/openni2-astra/`，其内容与上述目录对应。无需向系统库路径复制 SDK，也无需更新相机固件。

设置持久 USB 权限规则。使用需要访问相机的当前普通 Linux 用户执行以下命令。

```bash
printf 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="2bc5", ATTR{idProduct}=="0402", OWNER="%s", MODE="0660"\n' "$USER" | \
  sudo tee /etc/udev/rules.d/56-astra-s-case6.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=2bc5 --attr-match=idProduct=0402
udevadm settle
lsusb -d 2bc5:0402
```

先用 SDK 自带的 `SimpleRead` 验证深度流：

```bash
cd "$SDK"
chmod u+x SimpleRead
LD_LIBRARY_PATH="$PWD" timeout 8 ./SimpleRead
```

若 SDK 报 `no devices found`，检查 USB 枚举；若报 `Access denied`，检查对应 `/dev/bus/usb/<bus>/<device>` 的所有者；若设备被其他进程打开，可用 `fuser` 确认进程。测试或启动 ROS 节点前，先关闭其他占用相机的采集程序。

### 编译 ROS 2 相机节点

将驱动源码链接到独立的 ROS 工作空间，仅构建相机消息和相机节点。上游源码与本案例代码位于不同目录，方便固定版本和更新。

```bash
CASE="$HOME/Ascend310B/samples/case6"
VENDOR="$CASE/third_party/ros2_astra_camera"
WS="$CASE/ros2/astra_ws"
mkdir -p "$WS/src"
ln -s "$VENDOR/astra/src/astra_camera" "$WS/src/astra_camera"
ln -s "$VENDOR/astra/src/astra_camera_msgs" "$WS/src/astra_camera_msgs"
cd "$WS"
env -i HOME="$HOME" USER="$USER" PATH=/usr/bin:/bin LANG=C.UTF-8 PYTHONNOUSERSITE=1 \
  bash --noprofile --norc -c '
    source /opt/ros/humble/setup.bash
    export CMAKE_BUILD_PARALLEL_LEVEL=2
    colcon build --base-paths src --packages-select astra_camera_msgs astra_camera \
      --executor sequential --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
  '
```

已存在源码目录时直接检查来源和版本，避免重复创建链接。本次首次编译报 `nlohmann/json.hpp` 缺失，安装对应开发包后，两包增量编译成功。编译完成后应生成 `install/setup.bash`，通过以下命令确认 ROS 可定位组件：

```bash
source /opt/ros/humble/setup.bash
source "$WS/install/setup.bash"
ros2 pkg prefix astra_camera
ros2 component types | grep -E 'OBCameraNodeFactory|PointCloudXyzNode'
```

### 低负载 RGB-D 发布

Astra S 在当前驱动中请求 15 FPS 时仍可能协商到 30 FPS。为降低原始图像的复制、深度缩放和 DDS 序列化开销，Case6 提供 [publish_stride.patch](../ros2/astra_preview/publish_stride.patch)。驱动消费每一帧硬件数据，在转换为 ROS 图像之前按各数据流的步长选择发布帧，同时保留对应相机内参和图像时间戳。

相机和导航进程停止后，在首次编译前或现有工作空间的增量编译前应用补丁。补丁已应用时跳过该步骤。

```bash
cd "$WS/src/astra_camera"
patch --dry-run -p1 < "$CASE/ros2/astra_preview/publish_stride.patch"
patch -p1 < "$CASE/ros2/astra_preview/publish_stride.patch"
cd "$WS"
source /opt/ros/humble/setup.bash
export CMAKE_BUILD_PARALLEL_LEVEL=1
colcon build --packages-select astra_camera --executor sequential \
  --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
```

相机预览的 `color_publish_stride` 和 `depth_publish_stride` 默认均为 1；静态语义网格使用 RGB 步长 5、深度步长 3，分别对应约 6 Hz 和 10 Hz。保持 640×480、RGB-D 对齐和既有导航点云降采样。按 30 FPS 传感器模式计算，单份 RGB-D 原始图像载荷由约 46.08 MB/s 降至 11.67 MB/s，减少约 74.7%。USB 物理采集仍是 30 FPS。

在 310B4（8T）上逐级进行禁电静态检查。相机单独运行 60.04 秒，实际 RGB 5.93 Hz、深度 9.68 Hz，图像载荷 11.41 MB/s，CPU 平均 25.43%（系统总 CPU），无线接口发送 20,260 字节、收发丢包均为零。ESANet 与相机、桥接程序联合运行约 140 秒，其中 RViz2 连续接收约一分钟，2 cm 桌面网格实际融合约 0.72 Hz。55 秒 SSH 转发载荷为 5,996,415 字节（约 0.87 Mbps），待发送队列为空，未覆盖待发送消息，启动 ID 全程一致。上述阶段为 `observed-pass`，板端原始记录位于 `docs/evidence/8T/driver/nav/source-stride-camera-20261221/` 和 `source-stride-bridge-esanet-20261221/`。

完整融合导航的禁电会话 `20261221-193730-native-check` 成功激活 Nav2，并生成实际 ESANet 推理结果。约 105 秒时仍可读取资源记录，可用内存约 5 GiB，但导航阶段 CPU 多次达到 87%～97%（导航资源采样口径），随后 SSH、ICMP 均无响应，未达到 120 秒观察期限。期间尚未启动桌面转发，最近读取的底盘发送记录为零速度，静态稳定性验收为 `observed-fail`。原因尚未定位。

为进一步降低完整融合导航的开销，源码将桌面网格导航的 RGB 步长改为 10、深度步长改为 5，目标 RGB 3 Hz、深度 6 Hz，理论原始载荷约 6.45 MB/s。深度导航的 80×60 点云保留，限频上限从 5 Hz 调整为 8 Hz，避免对约 6 Hz 输入再次过度抽样。板卡恢复后单相机再次运行 60.04 秒，实际 RGB 2.96 Hz、深度 5.81 Hz、原始载荷 6.30 MB/s、CPU 24.89%、Wi-Fi 收发丢包均为零，证据目录为 `source-stride-low-camera-20261221/`。相对 30 FPS 原始图像载荷减少约 86%，相机 CPU 下降幅度较小，表明硬件采集与内部处理仍有固定开销。

禁电导航会话 `20261221-194333-native-check` 的 532 帧新鲜深度导航点云均非空，ESANet 推理输出正常，导航阶段 CPU 仍多次超过 90%。为避免再次失联，主动写入 STOP 结束会话，Nav2 生命周期清理完成，板卡启动 ID 未改变，随后可用内存恢复至约 6 GiB。该轮未完成 120 秒的观察期限。

追加优化使移动网格模式的 Python 感知桥接使用 ROS 2 原始序列化订阅，在有匹配的 RGB-D 帧并实际执行推理、网格采集或预览时才反序列化为 Image。ROS 原有解码器负责像素与完整消息解析，时间戳检查使历史缓冲可用于延迟位姿匹配。实际 ROS 消息序列化的 RGB 与 16 位深度图测试通过，合计 27 项本地相关测试通过。板端 `source-stride-lazy-bridge-esanet-20261221/` 的联合感知与 RViz2 测试继续生成 640×480、2 cm 网格，55 秒内没有 SSH 队列积压，融合频率约 0.72 Hz。仍需验证完整导航连续运行及定位时效后开展移动测试。

完整禁电复测 `20261221-194921-native-check` 中 437 帧新鲜深度导航点云均非空，ESANet 实际推理成功，语义结果年龄约 2.59 s。导航阶段 CPU 观测为 85%～95%，感知桥接单进程记录约 43% 的单核占用。为防止重复失联，主动结束本轮，未开启 RViz2 转发或电机使能。底盘串口有效反馈 1292 帧，校验和错误、帧尾错误均为零，最后发送速度为零。清理结束后开发板启动 ID 保持为 `bb0229d8-42cb-42a0-9840-ad5d6b91cb18`，SSH 正常、可用内存约 6170 MiB，未遗留本案例运行进程。完整融合导航的连续稳定性仍未通过验收，继续实车运动前应优先解决剩余的 CPU 调度压力。

## 启动与更换开发板后的验收

本案例 [`ros2/astra_preview/`](../ros2/astra_preview/) 保存当前实际使用的单播 XML、ROS 2 启动文件、Dockerfile、RViz 配置、性能测量和启动脚本。请将这些源码与上述工作空间部署到新板，当前未提交的本地调试版本可以通过 SSH 同步该小目录；发表后的版本可从对应教材仓库提交获取。

首次部署时，在板端复制 `board.xml` 为 `board.local.xml`，在电脑端复制 `docker.xml` 为 `docker.local.xml`，修改副本中的静态 peer 地址为当前板卡和电脑的 IP。电脑容器 XML 中的 `ExternalNetworkAddress` 需要填写电脑局域网地址。本地副本由启动脚本优先读取，已被 Git 忽略。两份配置使用相同的 ROS 域 78，Docker UDP 映射为 26910～26929。

开发板系统 shell 启动：

```bash
cd ~/Ascend310B/samples/case6/ros2/astra_preview
bash run_board.sh ~/Ascend310B/samples/case6/ros2/astra_ws
```

当前默认预览为 RGB 640×480、深度 640×480 和 80×60 点云。要发布完整 640×480 XYZ 点云，可增加 `full_cloud:=true`；要以较高精度预览，增加 `pointcloud_decimation:=4`，得到 160×120 点云。RGB 压缩率由启动参数 `jpeg_quality` 控制。

电脑在 WSL Ubuntu 中打开同一个案例预览目录：

```bash
cd /path/to/Ascend310/samples/case6/ros2/astra_preview
docker image inspect smart-car:humble >/dev/null || docker build --platform linux/amd64 -t smart-car:humble .
bash run_rviz.sh
```

该运行方式需要 Docker Desktop 已启动、WSLg 图形接口可用。RViz2 固定坐标系为 `camera_depth_optical_frame`，通过 DDS 订阅 RGB 压缩图、压缩深度图及预览点云。关闭时可在前台启动终端按 Ctrl+C，后台运行时只停止对应会话的进程。

建议完成以下验收后，再将相机用于其他项目：

| 层次 | 验收内容 |
| --- | --- |
| USB | 设备为 Astra S，VID/PID 和链路速率符合预期 |
| SDK | 普通用户打开设备，连续读取深度 |
| ROS 2 原始流 | RGB `rgb8` 和深度 `16UC1` 640×480 连续发布，验证非空帧及深度值 |
| 点云 | `PointCloud2` 数据长度与尺寸一致，Z 值为米，检查有限点及标称测距范围内点 |
| DDS | Docker 能发现并订阅三个预览话题，`measure_preview.py` 成功解码并统计接收速率 |
| 实物标定 | 将平面靶标放在 0.5、1.0、1.5 m 已知距离处，测量误差、无效像素和稳定性 |
| 环境复查 | CANN 版本、conda Python 版本及 `acl` 导入与安装前一致 |

独立距离靶标精度与与底盘、雷达的外参标定仍待实测。后续不同型号相机应重新核对 SDK、驱动支持列表、USB 模式及相机内参。

## 新开发板接入记录

更换开发板后，通过 `COM6`（115200）登录并核对 SSH 身份。以下是新板的独立记录，旧板的相机测试记录仍保留在本文后续章节。

| 项目 | 新开发板实测 |
| --- | --- |
| 板卡 | Ascend 310B4 / 8T |
| 有线 MAC | `网卡-10` |
| 无线 MAC | `网卡-02` |
| SSH 连接 | 局域网连接正常，按实际设备地址登录 |
| 系统 | Ubuntu 22.04.3 LTS |
| CANN | 8.0.0 |
| conda | `ascend`，Python 3.9.25，`acl` 导入成功 |
| ROS 2 Humble | 本轮 安装 `ros-humble-ros-base`，话题收发验证通过 |
| 相机 SDK | ARM64 OpenNI2 与 `liborbbec.so` 已部署至 `~/Ascend310B/samples/case6/third_party/openni2-astra/`，动态库依赖及传输 SHA-256 校验通过 |
| RGB 和深度 | 本轮 已通过 OpenNI2 双流采集验证，见下节 |

SDK 使用此前保存的 [ar-robotics/ros2_astra_camera 源码快照](https://github.com/ar-robotics/ros2_astra_camera/commit/4589ff05de252d3f15cfceea16df678daad7c922) 自带的 ARM64 库进行离线调试部署，库所在目录为 `astra/src/astra_camera/openni2_redist/arm64/`。相机尚未连接时，`SimpleRead` 已实际启动并报告未发现设备。ROS 专用相机节点随后编译通过，见下节。此部署未替换 CANN 或 conda 软件包。

### 新板相机取流验收

本轮测试中，相机通电后通过 USB 2.0 Hub 枚举为 `2bc5:0402 ASTRA S`，链路为 480 Mbps。初次打开报告 USB 权限不足。安装 `/etc/udev/rules.d/56-astra-s-case6.rules`，仅匹配该 VID/PID 的 USB 设备节点，并设置所有者为运行用户、权限为 `0660`。重新加载规则并触发设备后，普通用户可直接打开设备。

| 流 | 格式 | 实际帧尺寸 | 连续不同帧号数量 | 实测帧率 |
| --- | --- | --- | --- | --- |
| RGB | RGB888 | 640×480，921600 字节 | 60 | 29.6 FPS |
| 深度 | DEPTH_1_MM（16 bit） | 640×480，614400 字节 | 60 | 29.7 FPS |

双流已实际启用并完成采集、释放。对深度帧抽样统计，标称测距区间 400～2000 mm 的样本约占 5.2%，其中距离中位数约 1773 mm。当前现场超出量程的比例较高，后续使用已知距离的平面靶标验证深度精度。SDK 输出 USB 事件线程优先级警告，本次连续取流仍成功。未保存现场图像。

### Humble 安装验证

从 [ROS 软件源发布仓库](https://github.com/ros-infrastructure/ros-apt-source/releases/tag/1.3.0) 获取 Jammy 的签名密钥，使用清华 ROS 2 镜像安装 `ros-humble-ros-base`。APT 初始模拟显示新增 257 个包、升级和移除均为 0。正式安装退出码为 0。独立系统环境中 `ROS_DISTRO=humble`，系统 Python 3.10 成功导入 `rclpy`，`sensor_msgs` 和 `rclcpp` 均可定位，测试话题 `/case6_install_smoke` 收到 `humble_ok`。随后在原 `ascend` 环境复查 Python 3.9.25、PyACL 导入和 CANN 8.0.0 均正常。

### ROS 2 相机驱动编译与 RViz2 验证

本轮测试中，在新 8T 板的 `~/Ascend310B/samples/case6/ros2/astra_ws` 使用原上游源码快照构建 `astra_camera_msgs` 和 `astra_camera`。依赖通过 APT 安装，两次模拟均无现有包升级或移除。首轮相机节点缺少 `nlohmann/json.hpp`，安装 `nlohmann-json3-dev` 后增量编译，两包完成，保留上游编译器字符串读取警告。运行采用 RGB、深度双流 640×480@30 Hz，禁用 IR，使用上游 `PointCloudXyzNode` 发布 XYZ 点云。

| 板端话题 | 消息格式 | 观测频率 | 实测 |
| --- | --- | --- | --- |
| `/camera/color/image_raw` | Image / rgb8 | 27.8 Hz | 640×480，32 帧 |
| `/camera/depth/image_raw` | Image / 16UC1 | 26.24 Hz | 640×480，31 帧 |
| `/camera/depth/points` | PointCloud2 | 26.07 Hz | 640×480，30 帧；首帧 142916 个有限点，其中 16060 个 Z 位于 0.4～2 m |

电脑复用 `osrf/ros:humble-desktop` 镜像，容器 `case6-astra-rviz` 通过 SSH 转发三项可视化话题到隔离的本地 ROS 域，窗口 `/viewer/astra.rviz - RViz (Ubuntu)` 已启动，三项消息均已到达容器。网络转发为抽帧预览，完整尺寸的本机预览实测约 1.3～1.9 Hz，未达到板端发布频率。相机节点持续运行，复查原 conda Python 3.9.25、PyACL 和 CANN 8.0.0 正常。

### DDS 单播与压缩预览实测

本轮测试中，在同一块 Ascend310B4 / 8T 板上比较两种通信链路。开发板无线 MAC 为 `网卡-02`，本文使用文档专用示例地址表示开发板和控制端。双方位于 同一 Wi-Fi 网络，桌面为 Windows、WSL2 和 Docker Desktop（Docker Engine 28.1.1）。相机和 CANN 版本沿用上一节。

原 SSH 方案在板端将 ROS 消息序列化后经 zlib 压缩，再通过 SSH 标准输出送进桌面容器。直接 DDS 方案采用 Cyclone DDS、ROS 域 78、静态对等地址、关闭组播，并将 Docker 的 UDP 26910～26929 映射到 Windows 主机。容器用 `ExternalNetworkAddress` 广告电脑的实际局域网地址。域 78 的 RTPS 端口基数为 `7400 + 250 × 78 = 26900`，发现及数据单播端口从 26910 开始。该端口范围供 0～9 号参与者使用。两端的 `FragmentSize` 为 1200 B。保留了 Docker 内部隔离网络，未开启全局 host networking 或变更 Windows 防火墙。

组播探测时 Docker 发出了 UDP 数据报，但新板未接收到。显式单播测试中，新板发布 `/case6_dds_smoke`，Docker 容器成功订阅并收到字符串 `board_dds_ok`，之后才切换相机运行链路。

#### 预览组件与话题

| 组件 | 输入 | 输出 |
| --- | --- | --- |
| Astra 相机驱动 | Astra S USB | `/camera/color/image_raw`、`/camera/depth/image_raw` 与相机信息 |
| `image_transport republish raw compressed` | 640×480 RGB | `/camera/preview/color/image_raw/compressed`，JPEG |
| `image_transport republish raw compressedDepth` | 640×480 16UC1 深度 | `/camera/preview/depth_full/image_raw/compressedDepth`，PNG 深度压缩 |
| `image_proc::CropDecimateNode` | 深度图与相机内参 | `/camera/preview/depth/image_raw` 与同步的相机信息，横纵向 4 倍降采样，最近邻 |
| `depth_image_proc::PointCloudXyzNode` | 降采样深度及同步相机信息 | `/camera/preview/depth/points`，160×120 XYZ 点云 |

图像压缩及预览点云均使用 ROS 上游组件，RViz2 直接订阅三个预览话题，接收端 QoS 为 Best Effort、Volatile、队列深度 1。原始 RGB 和深度分辨率不变。为降低预览负载，最终配置默认不计算完整 XYZ 点云，按需通过 `full_cloud:=true` 启用原来的 640×480 点云组件。

#### 测量方法与数据

SSH 基线为上一轮完整分辨率转发，18 秒采样窗口内分别收到 RGB 29 帧、深度 32 帧、点云 22 帧，按首末消息到达时间计算频率。DDS 使用同一尺寸的 RGB 和深度图像及 160×120 预览点云，测量脚本先预热 3 秒，然后同时订阅三项数据 18 秒，计算相同的到达频率、平均载荷和载荷吞吐量。压缩图像首帧用 OpenCV 解码核实尺寸及数据类型，点云检查有限点数与 0.4～2 m 范围内点数。单客户端测量时暂停 RViz2，测量容器使用相同配置和端口，结束后恢复 RViz2。数据是消息到达率，未测量渲染帧率或端到端延迟。

| 运行方案 | RGB 帧数 / Hz | 深度帧数 / Hz | 点云帧数 / Hz |
| --- | ---: | ---: | ---: |
| SSH 完整尺寸转发 | 29 / 1.63 | 32 / 1.87 | 22 / 1.29 |
| DDS JPEG 95，完整点云另启，RViz 与测量并行 | 197 / 10.94 | 399 / 22.12 | 61 / 3.35 |
| DDS JPEG 参数 75，完整点云另启，RViz 与测量并行 | 203 / 11.28 | 391 / 21.70 | 66 / 3.73 |
| DDS JPEG 95，完整点云另启，单客户端 | 174 / 9.78 | 287 / 15.94 | 62 / 3.49 |
| **DDS 最终配置，完整点云按需启用，单客户端** | **129 / 9.49** | **303 / 16.75** | **71 / 3.92** |

并行测量是两个独立订阅者，Wi-Fi 条件和运行负载在各轮间可能波动。这几轮数据不能直接隔离某一参数的独立贡献。将 JPEG 参数从 95 改成 75 的试验中，平均载荷由 115390 B 变为 116378 B，未观察到预期的下降，最终恢复默认质量 95。

最终单客户端测试的有效载荷统计如下，Mbps 按收到的消息数据字段字节数除以采样时长计算，不含 DDS、UDP、IP、Wi-Fi 头部及重传流量。

| 流 | 原 SSH 单帧图像/点云载荷（压缩前） | DDS 单帧平均载荷 | DDS 最小～最大载荷 | DDS 实测载荷吞吐量 |
| --- | ---: | ---: | ---: | ---: |
| RGB | 921600 B | 115650 B | 115169～116308 B | 6.615 Mbps |
| 深度 | 614400 B | 56975 B | 53191～59682 B | 7.655 Mbps |
| XYZ 点云 | 4915200 B | 307200 B | 307200～307200 B | 9.672 Mbps |

最终三流合计接收载荷约 23.942 Mbps。RGB 解码得到 640×480 uint8，深度解码得到 640×480 uint16。点云首帧共有 19200 个点，其中有限点 9239 个，Z 位于 0.4～2 m 的点为 1004 个，坐标系为 `camera_depth_optical_frame`。未保存现场图像。原始 640×480 点云与预览点云同时运行时，板端独立订阅曾测得 RGB 21.66 Hz、深度 24.84 Hz、完整点云 4.2 Hz，因此最终将完整点云组件作为按需选项，避免持续生成未展示的全尺寸点云。

#### 部署和复现

本次预览配置位于 [ros2/astra_preview](../ros2/astra_preview/)。板端已按上一节编译 Astra 驱动。在 ROS 系统环境安装如下组件：

```bash
sudo apt install --no-install-recommends \
  ros-humble-rmw-cyclonedds-cpp \
  ros-humble-compressed-image-transport \
  ros-humble-compressed-depth-image-transport \
  ros-humble-image-proc ros-humble-depth-image-proc
```

本次为避免升级 Ubuntu 已有的 `libattr1`，Cyclone DDS 安装时额外指定了与其现有版本一致的 `libattr1-dev=1:2.5.1-1build1`。安装模拟为新增 9 个包、升级与移除为 0，随后安装 image_proc 与 depth_image_proc 再新增 3 个包、升级与移除为 0。根据目标板实测的已安装版本选择对应依赖。Docker 基于原有 `osrf/ros:humble-desktop` 构建 `case6-astra-dds:humble`，在新镜像中安装 Cyclone DDS 和压缩插件。

按照实际 Wi-Fi 地址配置 `board.local.xml` 和 `docker.local.xml` 后，在已编译驱动的开发板运行：

```bash
cd ~/Ascend310B/samples/case6/ros2/astra_preview
bash run_board.sh ~/Ascend310B/samples/case6/ros2/astra_ws
```

如需要完整点云，可追加 `full_cloud:=true`。本次离线调试部署将板端这些文件放在 `astra_ws/dds/`，运行日志为 `astra_ws/reports/dds-preview-v3.log`。电脑在 WSL Ubuntu 中进入同一预览目录，构建镜像并运行：

```bash
docker image inspect smart-car:humble >/dev/null || docker build --platform linux/amd64 -t smart-car:humble .
bash run_rviz.sh
```

单客户端测量在 RViz 暂停后，使用相同 XML、ROS 域和 UDP 映射，在测量容器中执行 `python3 /viewer/measure_preview.py`。测量结束后重新启动 RViz2。

#### 本轮处理的兼容性问题

- Docker 镜像里的 ROS 源配置含 `deb-src`，清华镜像没有对应源码索引，构建时仅保留二进制 `deb` 源后成功。
- `CropDecimateNode` 在构造时读取输入 QoS。初始与相机同时加载时，降采样输出为 Best Effort，而点云组件请求 Reliable，导致无点云。改为相机开始发布后延迟加载降采样及点云组件，验证后有连续 160×120 点云输出。
- `image_transport republish` 对输出插件使用 `out/compressed` 和 `out/compressedDepth`，需要分别重映射完整话题名。
- 当前 Docker 里 RViz2 的图像插件会打印五参数 `subscribeImpl` 未覆盖的消息。板端最终确认三个话题均有 `rviz` 直接订阅者，测量容器能正确解码 RGB、深度并接收点云。本次未直接采集 RViz 渲染计数器。
- 切换预览进程时，上游相机组件一次未及时退出，确认是原相机容器 PID 后结束该进程并重新打开 USB，相机复测成功。

该阶段 RViz2 容器恢复运行，板端确认三项话题各有一个 `rviz` 订阅者。CANN 8.0.0、conda `ascend` 的 Python 3.9.25 和 PyACL 导入均复查正常。底盘、Nav2 和 SLAM 未参与此测试。

参考上游实现：[Cyclone DDS 配置参考](https://cyclonedds.io/docs/cyclonedds/latest/config/config_file_reference.html)、[Docker 主机网络说明](https://docs.docker.com/engine/network/drivers/host/)、[image_proc 降采样](https://github.com/ros-perception/image_pipeline/blob/humble/image_proc/src/crop_decimate.cpp)、[depth_image_proc XYZ](https://github.com/ros-perception/image_pipeline/blob/humble/depth_image_proc/src/point_cloud_xyz.cpp)。

### 第二轮 DDS 通信优化与渲染测量

#### Wi-Fi 链路测试

本轮 对使用中的 8T 板和 Windows 电脑进行网络检查。电脑和板端都连接到同一 5 GHz AP，BSSID 为 `网卡-01`，频率 5180 MHz。电脑 RSSI 为 −40 dBm，板端 `iw dev wlan0 link` 在测量期间为 −67～−72 dBm，发送物理协商速率约 434 Mbps；板端 NetworkManager 显示信号 62%，电脑为 93%。RViz2 运行期间电脑到板端的 12 次 ICMP 探测无丢包，延迟 43～89 ms，平均 63 ms。

采用板端已有的 `iperf3` 和 Docker 中的临时 iperf3 服务，暂停 RViz2 的数据订阅，分别测试上下行 TCP 和板端到电脑的 UDP。服务通过 Docker 映射电脑局域网地址的 TCP/UDP 5201，传输时长均为 10 秒，UDP 数据报载荷为 1200 B。结果如下：

| 测试方向/协议 | 发送速率（Mbps） | 接收速率（Mbps） | 重传或丢包 |
| --- | ---: | ---: | --- |
| 板 → Docker TCP | 47.50 | 44.84 | 0 次 TCP 重传（发送端计数） |
| Docker → 板 TCP | 112.65 | 103.12 | 21 次 TCP 重传 |
| 板 → Docker UDP 25 Mbps | 25.00 | 约 24.43 | 丢 596 / 26040 包，2.29%，抖动 0.289 ms |
| 板 → Docker UDP 50 Mbps | 45.06（50.00 为目标） | 约 41.24 | 丢 3976 / 46935 包，8.47%，抖动 0.144 ms |

两个 UDP 测试的发送端 JSON 中 `end.sum.sender` 均为 true，发送速率取 `end.sum.bits_per_second`，接收速率约值由实际发送速率与丢包比例估算。完整 JSON 留在板端 `astra_ws/reports/network/tcp-up.json`、`tcp-down.json`、`udp25.json`、`udp50.json`。

板端到 Docker 的实际吞吐及 UDP 丢包是本次测出的整条链路现象，包含无线及 Docker 网络转发。信号强度明显低于电脑，天线、安装方向或周边遮挡可能影响结果，尚不能将全部丢包归因于天线。用户选择继续以板端边缘计算为主，暂缓更换天线和更细的网络定位。

#### 参数修改和数据对比

原始 RGB-D 保持 640×480。当前预览配置将 DDS `MaxMessageSize` 设置为 1300 B，`FragmentSize` 保持 1200 B，减少路径上的 IP 分片；启动时将 `out.jpeg_quality` 设为 75；将深度预览横纵向各 8 倍降采样，以相机信息同步生成 80×60 的点云。启动质量参数与前一阶段运行时修改参数的区别已由实际 JPEG 载荷验证。保留 `pointcloud_decimation:=4` 和 `full_cloud:=true` 选项供需要更高密度时使用。

采样采用前一阶段相同的单客户端方案，预热 3 秒，统计 18 秒，RViz2 在测量期间关闭，测完恢复。其余硬件与图像分辨率一致。三个数据流的实测如下：

| 流 | 优化前接收频率（Hz） | 优化后帧数 / 频率（Hz） | 帧平均载荷前/后（B） | 优化后载荷吞吐（Mbps） |
| --- | ---: | ---: | --- | ---: |
| RGB | 9.49 | 271 / 15.03 | 115650 / 44041 | 5.300 |
| 深度 | 16.75 | 246 / 13.70 | 56975 / 56316 | 6.152 |
| 预览点云 | 3.92 | 292 / 16.20 | 307200 / 76800 | 9.959 |

优化后总载荷吞吐为 21.411 Mbps。RGB 解码为 640×480 uint8，压缩格式为 `rgb8; jpeg compressed bgr8`，单帧最小 43282 B，最大 46024 B；深度为 640×480 uint16，格式 `16UC1; compressedDepth`，单帧最小 53458 B，最大 58431 B。80×60 点云首帧含 4800 个点，有限点 2413 个，Z 位于 0.4～2 m 的点有 256 个，坐标系为 `camera_depth_optical_frame`。

RGB 和点云接收率分别提高约 1.58 倍、4.13 倍，均达到 10 Hz 目标。深度接收率降低至 13.70 Hz，仍超过 10 Hz。这是同时改变报文尺寸、JPEG 质量和点云密度的组合试验，不能将改善比例归因于其中单个参数。80×60 点云仅用于网络可视化，板端的感知计算可使用原始 RGB-D 或按需生成完整点云。

#### RViz2 实际渲染频率

桌面实际使用 Mesa 软件 OpenGL 渲染，容器固定 RViz2 Frame Rate 为 30。初步的 Gallium HUD 给出约 125 FPS，其计数包含多个绘制表面，不能作为单个 RViz 视口的绘制频率。为明确实际渲染行为，在同一显示布局下通过 `measure_glx.c` 和 `run_render_probe.sh` 对 `glXSwapBuffers` 进行每个 drawable 的独立计数，不改变渲染参数。采样以单调时钟统计约每秒的实际缓冲区交换次数，再按总次数/总时长计算频率。

| 绘制表面 | 优化前（FPS） | 优化后（FPS） |
| --- | ---: | ---: |
| 主三维视口 933×796 | 31.05（17.39 s，17 个窗口） | 31.26（18.43 s，18 个窗口） |
| 图像视口 393×128 | 31.31 | 31.25 |
| 图像视口 393×127 | 31.50 | 31.25 |

主视口前后均接近 RViz2 配置的 30 FPS。优化前的点云接收率明显偏低，而 OpenGL 渲染循环正常，说明画面更新瓶颈主要出现在数据到达频率。上述 GLX 指标是应用提交缓冲区的频率，可重复绘制最近一帧数据，不能替代屏幕硬件刷新率、时延或相机新帧率。原始绘制统计暂存于开发电脑 `tmp/case6-network-test/render-baseline.txt` 与 `render-optimized.txt`。

复测渲染时可使用现有 RViz Docker 启动配置，将容器命令临时换成 `bash /viewer/run_render_probe.sh`，通过 `docker logs` 读取 `GLX_FPS`。此方法适用于当前 WSLg/GLX OpenGL 路径；其他图形后端需选择相应的计数方式。

最终三项 ROS 2 话题均重新由 RViz2 直接订阅，原始 RGB 和深度话题保持可用，复查 CANN 8.0.0、conda Python 3.9.25 以及 PyACL 导入均正常。

本轮 在案例 6 的香橙派 AIpro 8T 上只读核对，板端时间为 本轮测试中，主机名 <开发板主机名>。**识别结论：当前接在 R550 小车上的深度相机是奥比中光 Orbbec Astra S，属于短距离结构光 RGB-D 相机，不是通用 UVC 摄像头。** 本轮只确认了设备身份、USB 接口和音频枚举，没有启动深度、红外或彩色取流。

## 识别结果与板端依据

`observed`。`lsusb -d 2bc5:0402` 返回：

```text
Bus 005 Device 012: ID 2bc5:0402 Orbbec 3D Technology International, Inc ASTRA S
```

`sysfs` 同时报告 `idVendor=2bc5`、`idProduct=0402`、`manufacturer=ORBBEC`、`product=ASTRA S`，`udevadm` 报告 `ID_MODEL=ASTRA_S`。三个独立入口一致，因此可以按 USB 产品字符串确定为 **Astra S**。总线号和设备号在重新插拔后会变化，复用身份时应匹配 `2bc5:0402`，不要写死 `Bus 005 Device 012` 或 `/sys/bus/usb/devices/5-1.3`。

板端 `arecord -l` 还列出 `card 1: S [ASTRA S], device 0: USB Audio [USB Audio]`，与 USB 产品字符串一致。查询结果来自 `lsusb`、`sysfs`、`udevadm`、`v4l2-ctl`、`arecord` 和 USB 配置描述符，没有通过拆机或外壳丝印判断。随车资料与本次结果的关系见[底盘与自研驱动](06-r550-chassis-driver.md)。

Astra S 是 Astra 系列中的短距型号。奥比中光[归档的 Astra 系列产品页](https://www.orbbec.com/products/archived-products/astra-series/)把 Astra（长距）、Astra S（短距）和 Astra Pro Plus（高分辨率彩色）列为不同型号。这里记录的是经典结构光 **Astra S**，不是 Astra Pro、Astra Mini S、Astra 2，也不是名称相近的 Astra Stereo S U3。

## 厂家标称的功能与规格

`documented`。以下数值来自奥比中光归档产品页和《[Astra S 3D 摄像头产品规格书 v1.0](https://ai.baidu.com/file/D6BD868D70D0436C84491BCE55BF4130)》（公开转载）。规格书声明参数为理论值、存在个体差异，所以下表是选型和验证的起点，不是本车的实测结果。

| 项目 | 厂家标称值 | 对使用者的含义 |
| --- | --- | --- |
| 深度原理 | 结构光；硬件含一个 IR 摄像头、一个 RGB 摄像头、一个 LDM 红外激光发射器，以及奥比中光 ASIC 和 ISP | 深度由相机内部芯片计算后输出，不要求昇腾 NPU 参与原始深度采集 |
| 标称波长、激光安全 | 850 nm；Class 1 激光 | 用于室内深度感知；不要直视发射口，也不要把标称 Class 1 解读为可随意照射镜头 |
| 深度距离 | 0.4–2 m | 适合近距离感知；比长距 Astra 的 0.6–8 m 更近，但不能据此期待 2 m 以外的深度 |
| 标称精度 | 1 m 处 ±3 mm | 是特定条件下的厂家指标，不是本车在全量程、所有材质上的精度保证 |
| 基线 | 75 mm | 结构光三角测量的硬件基线 |
| 深度视场角 | H 58.4°、V 45.5° | 用于估算车头前向覆盖；实际安装还需加支架倾角 |
| 彩色视场角 | H 63.1°、V 49.4° | 与深度视场不同，叠加彩色与深度时不能把两者的像素直接一一对应 |
| 输出 | 深度图、IR、RGB；SDK 可将原始深度和彩色转换为点云 | 点云是 SDK 计算的产物；本轮没有验证输出格式、配准或点云质量 |
| IMU、触发接口 | 均为 N/A | 相机本身不提供姿态、角速度或硬件触发，不能替代车上的 IMU 或雷达 |
| 数据与供电 | USB 2.0 Type-A 单缆同时传输数据和供电；功耗平均小于 2.4 W | 接入带电源的 USB 端口；实际分配到的电流还受主机、Hub 和其他外设影响 |
| 使用环境 | 室内，10–40 ℃，10%–85% RH | 强光、逆光、反光和透明物体对结果的影响仍需实测 |

### 厂家资料中的分辨率差异

产品规格书内部有两种写法。确定工程档位前，需要以实际设备通过匹配的 SDK 协商出的流能力为准：

| 数据流 | 规格书第五节规格表 | 规格书 3.2 节功能介绍 | 归档产品页 |
| --- | --- | --- | --- |
| 深度 | `1280×1024@7 FPS`、`640×480@30 FPS`、`320×240@30 FPS`、`160×120@30 FPS` | 列出相同的四档 | 写最高 `640×480@30 FPS` |
| 彩色 | `1280×960@7 FPS`、`640×480@30 FPS` | `1280×720@7 FPS`、`640×480@30 FPS` | 系列通用表写 `640×480@30 FPS`，高分辨率行另标 Pro Plus |

量程也有同类差异：规格书简介和第五节规格表写 0.4–2 m，归档产品页同样写 S 为 0.4–2 m；规格书 3.2 节却写输出 20–400 cm。本文采用出现于简介、规格总表和官网归档页的 **0.4–2 m**，不把单处 20–400 cm 当作更高性能的证据。

`inferred`。工程上先以多处一致的 `640×480@30 FPS` 作为候选基础档位，不能把 1280 档直接写进启动参数或性能预算。高分辨率档位是否存在、实际帧率、丢帧与带宽，都必须由 Astra S 自己的 SDK 枚举和取流确认。**本轮没有取流，因此上述任何深度或彩色模式在本车上都仍是 `untested`。**

## 在 R550 上位机上看到的接口形态

`observed`。当前相机以 USB 2.0 高速模式枚举（`bcdUSB=2.00`、`speed=480`，即 480 Mbit/s），配置描述符声明 `bMaxPower=500 mA`，共有三个接口：

| 接口 | USB 描述符 | 当前绑定或用途 |
| --- | --- | --- |
| 0 | Vendor Specific `ff/00/00`，无内核驱动，两个 Bulk IN 端点 `0x81`、`0x82`，`wMaxPacketSize=512` | 相机厂商自定义数据通道；本次未从端点取流，未判定两条流与端点的对应关系 |
| 1 | Audio Control `01/01/00` | `snd-usb-audio`；UAC 1 音频控制 |
| 2 | Audio Streaming `01/02/00`，备用设置 1 有一个等时 IN 端点 `0x83` | `snd-usb-audio`；UAC 1 音频采集 |

这说明相机是一个复合 USB 设备：相机数据走厂商自定义接口，拾音则走标准 USB Audio Class。后者不需要 Orbbec 相机驱动。

### 它不是即插即用的 UVC 深度摄像头

`observed`。板端 `v4l2-ctl --list-devices` 只有 `vin-media_mainpath (platform:media:isp-vir0)` 及其 `/dev/video0`、`/dev/video1`，属于平台 ISP 的 `media:isp` 设备；没有 `/dev/v4l/by-id` 指向 Astra S。`uvcvideo` 模块虽已加载，但引用计数为 0，三个 Astra S 接口中也没有 `uvcvideo`。规格书还明确写着彩色数据“非 UVC”。

因此：

- 不能用 `/dev/video0`、`cv2.VideoCapture(0)` 或普通 V4L2 预览工具判断这台相机是否正常；那些节点不是 Astra S。
- 需要与 Astra S 匹配的 **Orbbec OpenNI SDK／OpenNI2 驱动**或基于该栈的 ROS 驱动，才能走厂商接口取得深度、IR 和彩色。只凭系统包里有 `libOpenNI2.so.0` 不能证明 Astra S 已能出流。
- 本轮在常规库目录查到 `libOpenNI2.so.0` 和 `libDummyDevice`、`libOniFile`、`libPS1080`、`libPSLink` 等驱动文件，检索范围内没有查到名称含 Orbbec 的驱动库；没有据此判断现有驱动能否识别 Astra S，因为尚未调用 SDK 枚举设备。系统 Python 3 也没有 `openni` 或 `openni2` 模块。
- 系统 udev 规则中没有匹配 `2bc5` 的条目。对应 USB 设备节点为 `root:root`、`0644`；运行用户属于 `video` 等组，使用普通用户权限。`inferred`：默认的 USB 设备写权限可能不足，实际打开前要核对适用驱动要求的 udev 规则和权限。本轮没有修改规则，也没有尝试打开相机，不能把权限问题写成硬件故障。

## 麦克风与相机的不同接入路径

`observed`。ALSA 已把 `card 1: S [ASTRA S]` 识别为采集声卡。UAC 描述符声明两声道、16 bit PCM，支持 8000、16000、32000、48000 Hz；这只能证明接口能力和枚举状态，尚未录音验证音质、各采样率或两声道拾音的一致性。

`documented`。规格书的硬件组成写有 MIC，但相机图像数据是非 UVC；本次描述符进一步确认音频部分走标准 UAC。拾音可以按普通 ALSA 声卡处理，深度和彩色不能照搬这条路径。

## 对智能小车使用的实际意义

- `inferred`。Astra S 的优势是约半米到两米内提供密集的深度和彩色信息，可补二维激光雷达只有一个扫描面、难以描述低矮或悬空物体形状的不足；它也可用于近距离手势、物体识别和三维点云实验。量程短、厂家限定室内使用，且没有 IMU，因此不应把单个相机当作当前建图的替代品，也不能仅凭有深度图就宣称已完成避障验证。
- `inferred`。使用前需确认镜头前的雷达支架、车体、线缆是否遮挡其深度或彩色视场；安装后还要标定彩色与深度的关系、相机相对车体或雷达的外参，并为融合处理时间同步。厂家给出的视场角不能代替实车安装后的有效视场测试。
- `inferred`。相机自身的 ASIC 只解决结构光深度计算；若还要做目标检测、点云分割、DVPP 预处理或昇腾 NPU 推理，需另做数据拷贝、格式转换、模型输入合同和精度验证。相机可枚举不等于 NPU 推理链路已经打通。
- `observed` 与 `inferred`。它走 USB 2.0 高速链路，单缆供电；车端同一 USB 总线上还有多路串口和其他 USB 音频设备。同时开启深度、彩色、红外或高分辨率时，应核对 USB Hub、供电余量和有效带宽，不能只比较“最高帧率”。

## 本轮证据边界

| 项目 | 状态 | 依据 |
| --- | --- | --- |
| USB 枚举、型号、VID/PID | `observed-pass` | `lsusb`、`sysfs`、`udevadm` 三处一致 |
| UAC 枚举、声卡注册 | `observed-pass` | ALSA `card 1`、UAC 描述符 |
| 相机专用 udev 权限、SDK 可用性 | `untested` | 只读检查到现状与潜在权限缺口，未修改、未打开设备 |
| 深度、IR、RGB 取流和实际帧率 | `untested` | 本轮未调用 SDK，未开始取流 |
| 实际测距范围、精度、延迟、强光与材质影响 | `untested` | 仅有厂家标称值 |
| 彩色—深度配准、点云、ROS 2 话题 | `untested` | 需匹配驱动与实车采集后再验证 |
| 外参、遮挡、时间同步和感知融合 | `untested` | 尚无本轮测量数据 |
| NPU/DVPP 推理与避障 | `untested` | 不能用 USB 枚举代替模型和实车验收 |

## 复现只读识别与建议的下一步

在已连接相机的板端执行下列命令即可复核身份与接口形态；它们不启动相机流，也不改变硬件状态：

```bash
lsusb -d 2bc5:0402
udevadm info -q property -p /sys/bus/usb/devices/5-1.3 |
  grep -E '^(ID_USB_DRIVER|ID_VENDOR|ID_VENDOR_ID|ID_MODEL|ID_MODEL_ID|ID_BUS)='
v4l2-ctl --list-devices
arecord -l
```

`sysfs` 路径 `5-1.3` 是本次枚举路径，重插后可能变化。`lsusb` 的 `2bc5:0402` 才是最稳定的定位键；`/dev/video0`、`/dev/video1` 不是 Astra S。

`untested` 的后续最小验收建议是：先让匹配的 Orbbec OpenNI SDK 或 ROS 驱动在正确的设备权限下枚举到 Astra S，并查询设备实际支持的流配置；再从 `640×480@30 FPS` 的深度或彩色单流开始，记录实际分辨率、像素格式、帧率、丢帧和异常日志；深度和彩色分别通过后，再串到 ROS 2、点云或 NPU 应用。升级固件、修改 udev 权限或安装 SDK 都不在本次只读识别范围内。

参考资料：

- Orbbec，[Astra Series: Structured Light Cameras](https://www.orbbec.com/products/archived-products/astra-series/)，归档产品页。
- 深圳奥比中光科技有限公司，[《Astra S 3D 摄像头 产品规格书 v1.0》](https://ai.baidu.com/file/D6BD868D70D0436C84491BCE55BF4130)，公开转载。
- 本仓库，[底盘与自研驱动](06-r550-chassis-driver.md)、[纯雷达房间建图](08-r550-pure-lidar-mapping.md)。
