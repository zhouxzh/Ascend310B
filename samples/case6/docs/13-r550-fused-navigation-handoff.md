# R550 融合自主探索、三维建图与自动返航验收

## 最新验收状态

2026-12-19 19:46（板端时间）用户重新上电后恢复连接。板卡改为从原旧板 DHCP 地址 `192.168.1.116` 上线的另一块 Orange Pi AIpro 8T（无线 MAC `28:f5:2b:a7:e9:a0`），Windows OpenSSH 调试密钥被拒绝，改用 WSL 已有密钥 `~/.ssh/ascend310b_ed25519` 登录。18:34 失联原因仍未确定，不能归因为驱动故障。

**截至 20:35，5 m 与 3 m 两种限界的完整实车流程均已通过，但各自都触发过一次角速度保护，靠受控暂停/恢复继续完成。** 5 m 会话 `20261219-202521-native` 自主完成 5 个目标并从约 `(1.30, 0.47)` m 返回，日志 `returned to start`，恢复后的终态估计位置 `(0.170, 0.068)` m，距本轮起点 `0.183 m`；3 m 会话 `20261219-203113-native` 自主完成 5 个目标并从约 `(0.33, 1.08)` m 返回，日志 `returned to start`，终态估计位置 `(0.117, 0.103)` m，距起点 `0.155 m`。两者都只触发一次保护并恢复一次，未达到三次恢复上限；所有实车会话退出后均确认串口无占用、进程退出、最后写零。返航精度是位姿估计残差，不是外部卷尺或定位真值。

| 项目 | 接手时应使用的配置或证据 |
| --- | --- |
| 目标板 | Ascend310B4 / 8T，Orange Pi AIpro，Ubuntu 22.04 arm64，ROS 2 Humble |
| 无线 MAC | `28:f5:2b:a7:e9:a0`，最近一次 IP `192.168.1.116` |
| 板端工作目录 | `/home/HwHiAiUser/Ascend310B/samples/case6` |
| 系统环境 | 现有 CANN 与 `ascend` conda 环境，禁止在本次导航调试中升级或重建 |
| 源码 | 基线提交 `cea6ee4b8de16c3c269097b0cb85b987699c3911`，叠加当前本地工作树的未提交 case6 改动（`offline-debug`） |
| 最新构建 | CTest 7/7，耗时 51.69 s；驱动二进制 SHA-256 `8c82bbc04b949a7b03223f30282bc5597e8b1f6abd119f03cd98a21f95e9f299` |
| 最新 5 m 五目标复测 | `docs/evidence/8T/driver/nav/20261219-202521-teaching-recovery5/session.log` → `20261219-202521-native/`；5 次成功、1 次受控恢复、`returned to start`，残差 0.183 m |
| 最新 3 m 五目标复测 | `docs/evidence/8T/driver/nav/20261219-203113-teaching-3m/session.log` → `20261219-203113-native/`；5 次成功、1 次受控恢复、`returned to start`，残差 0.155 m |
| 最新成功保存的地图 | 3 m 会话 `20261219-203113-native/` 的 `final.pgm`、`final_fused.pgm`、`final.bt`；5 m 会话同名文件也保留在 `20261219-202521-native/` |

当前工作树包含尚未提交的开发和调试改动，不具备固定公开提交的发布复现证据。复测使用现有部署的文件，发布前再固化并核对源码版本。

## 正式运行链路

| 代码或配置 | 职责 |
| --- | --- |
| [`native_room.py`](../ros2/src/ascend_r550_navigation/native_room.py) | 拉起 ROS 节点、融合占用图、管理任务生命周期和保存地图；记录启动位姿和成功动作数量、通过 Nav2 发出返航目标；记录连续运动遥测，驱动失能时受控暂停/恢复（最多 3 次） |
| [`room_explorer.patch`](../ros2/src/ascend_r550_navigation/room_explorer.patch) | 基于 explore_lite 选择未知边界附近已知自由观测点，等待 Nav2 动作结果 |
| [`room.xml`](../ros2/src/ascend_r550_navigation/config/room.xml) | Nav2 原生规划、跟踪、恢复流程（清图、前进、倒车、等待） |
| [`nav.yaml`](../ros2/src/ascend_r550_navigation/config/nav.yaml)、[`track.yaml`](../ros2/src/ascend_r550_navigation/config/track.yaml)、[`room.yaml`](../ros2/src/ascend_r550_navigation/config/room.yaml) | EKF、SLAM、SmacPlannerHybrid、RPP、速度平滑、Collision Monitor 参数 |
| [`rgbd.yaml`](../ros2/src/ascend_r550_navigation/config/rgbd.yaml)、[`depth_memory.yaml`](../ros2/src/ascend_r550_navigation/config/depth_memory.yaml)、[`bounded_exploration.yaml`](../ros2/src/ascend_r550_navigation/config/bounded_exploration.yaml) | 深度障碍层、局部 VoxelLayer、OctoMap 障碍记忆、教学探索边界 |
| [`cyclonedds_room.xml`](../ros2/src/ascend_r550_navigation/config/cyclonedds_room.xml) | 板端本机 Cyclone DDS 发现配置，自动参与者索引最大 40 |
| [`control.cpp`](../ros2/src/ascend_r550_driver/src/control.cpp) | 将 Nav2 最终速度写入轮趣串口，核对命令编码、反馈及通信状态 |
| [`run_live.sh`](../ros2/rviz/run_live.sh) | 电脑端 Docker RViz2，用现有单向 SSH 映射显示地图、TF、小车模型、激光点、局部代价地图和三维点云 |

数据流为 M10P `/scan` 与里程计、IMU 进入 SLAM Toolbox，Astra S 深度点云进入 Nav2 代价地图和 OctoMap。OctoMap 投影的占用格合入 `/room/fused_map`，教学边界图 `/room/exploration_map` 供探索器和全局代价地图使用。Nav2 独立负责路径规划、局部跟踪、进度检查和恢复，输出 `/room/nav_vel → /room/smoothed → /room/safe_cmd_vel → 底盘串口`。

原有 `trial.py` 与分段运动诊断工具仅供独立历史标定使用，正式探索与返航通过 `NavigateToPose` 动作执行。五目标上限按不同 UUID 的 `STATUS_SUCCEEDED` 计数，探索器暂停后等待现有动作结束，再发送捕获的启动位姿。无可用前沿也可能提前结束探索并返航，因此退出码 0 或保存文件都不足以证明“五目标”验收。

## 当前部署参数与运动学依据

| 参数 | 当前值 |
| --- | --- |
| 教学任务 | `--explore-radius 5.0`；完整测试 `--max-explore-goals 5`，返航分支单目标测试 `--max-explore-goals 1` |
| 深度图及导航点云 | 320×240@30 Hz，80×60 XYZ 点云，导航节流 8 Hz，OctoMap 支路 0.5 Hz（配置频率） |
| 激光雷达 | M10P 原始 `/scan` 保持用于避障，SLAM 支路 `/room/slam_scan` 节流 5 Hz |
| 安装坐标 | 雷达 `(0.121, 0, 0.220)` m，相机 `(0.205, 0, 0.150)` m，相对 `base_footprint` |
| 转弯半径 | 保守复测 `minimum_turning_radius: 0.32 m`，REEDS_SHEPP；与 0.07 m/s、0.22 rad/s 对应 |
| RPP | 本轮保守复测期望线速度 0.07 m/s，lookahead 0.35 m，调节最低速度 0.05 m/s，接近目标最低 0.05 m/s，10 Hz |
| 平滑器 | 本轮保守复测最高前进 0.07 m/s、倒车 0.05 m/s、角速度 ±0.22 rad/s；加/减速 `[0.12, 0, 0.12]` / `[-0.25, 0, -0.25]`，20 Hz |
| 驱动导航范围 | 驱动保护上限仍为 `vx ∈ [-0.08, 0.10]` m/s、`abs(wz) ≤ 0.401` rad/s；上游平滑器已收紧到上表保守值，不靠放宽保护解决超调 |
| TF | EKF 发布偏移 0.10 s；RPP 单次 TF 查询容忍 0.08 s，Nav2 连续控制异常容忍 2.5 s |
| CPU 调度 | 可用 CPU 为 0–2，驱动单独使用最后一核；其余进程和会话使用剩余核，OctoMap `nice 10`，相机、规划器、探索器 `nice 3` |
| 本机 ROS | `ROS_DOMAIN_ID=90`、`ROS_LOCALHOST_ONLY=1`、`RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` |

差速车弧线半径满足 $R=|v/\omega|$，取已有直行测得的 0.10 m/s 和独立实车转向标定的 0.40 rad/s 得到 0.25 m。轮距约 0.160 m，在该弧线目标下两轮理论线速度分别为 0.068 和 0.132 m/s。历史落地直行 0.10 m/s 的写零后余程约 4.3–4.9 cm。0.40 rad/s 已有独立转向试验，新线速度、角速度组合的实际弧线响应仍须验证。RPP 根据路径曲率连续输出角速度，0.40 rad/s 是可用上限。

原有 0.09 rad/s 上限使狭窄弯道只能以很小的线速度跟踪，低速轮速环存在启动死区和超调的实测问题。此次同步提高原生 Nav2 速度范围和底盘接受范围，回归测试确证串口可编码 0.10 m/s、0.40 rad/s 的组合。下位机 PI 的根因、轮速实际响应及制动余转在最新组合上仍未获得实车数据。

## 关键实测记录

板端报告目录统一为 `docs/evidence/8T/driver/nav/`。以下会话均为 8T 的独立启动位置和地图坐标系。

| 会话 | 实际观测 | 证据状态 |
| --- | --- | --- |
| `20261219-160941-native` | Nav2 10 个目标成功、2 个失败；融合地图已知 32246 格（51.6 m²），保存二维与三维地图 | `observed-pass` 部分探索，未验收自动返航 |
| `20261219-164335-native` | 5 m 模式曾成功 9 个探索目标，返航因起点致命占用及倒车受阻失败 | `observed-fail` 完整流程 |
| `20261219-170345-native-check` | 原生全局足迹清除和局部 VoxelLayer 禁电回归，非零串口帧 0，二维、融合和三维地图保存，退出码 0 | `observed-pass` 禁电检查 |
| `20261219-181254-native` | 近墙起点的 Nav2 `DriveOnHeading` 前进脱困成功，随后 TF 查询阻塞、控制指令断流，驱动 `stale_command` | `observed-fail` 连续探索 |
| `20261219-181532-native` | 降低 SLAM、深度和 OctoMap 支路负载后，仍因 `stale_command` 中断；二维和三维图已保存 | `observed-fail` 连续探索 |
| `20261219-182113-native` | RPP 缩短 TF 查询、EKF TF 偏移、控制链分核，首次出现约 250 ms 串口写帧间隔，驱动 `stale_feedback` | `observed-fail` 连续探索 |
| `20261219-182352-native` | Cyclone DDS 默认自动参与者索引耗尽，驱动启动失败；随后配置 `MaxAutoParticipantIndex=40` | `observed-fail` 启动，后续启动已通过 |
| `20261219-182537-native` | Cyclone DDS 全部导航节点激活，控制器 6 次短 TF 外推失败、1 次控制循环超频告警，无 `stale_command` 或 `stale_feedback` 停车；最终角速度异常触发 `invalid` | `observed-pass` 启动和通信改善；`observed-fail` 运动任务 |
| `20261219-183402-teaching-5-goals` | 最新 0.40 rad/s 版 CTest 7/7 后启动，随后 SSH 超时、ARP 未发现原 MAC；节点和实车结果未知 | `blocked`，需恢复连接 |

## 2026-12-19 晚恢复后的实车结果

`observed-pass`。恢复连接后的禁电检查 `20261219-195705-native-check` 在最新 RGB-D、OctoMap、融合地图、5 m 边界与 Nav2 全部激活后以退出码 0 收尾；发送记录 1174 条，非零运动命令 0 条，三个地图文件保存成功。首次禁电检查 `195146-native-check` 发现 `depth_camera` 在 SIGINT 超时后被 SIGTERM 结束，原收尾逻辑把预期的 `-15` 误记为失败；现仅对实际发送过的信号对应的退出码免除误报，SIGSEGV 等异常仍报错。同时修复 Humble `topic_tools/throttle` 在关闭时可能因 rclcpp 上下文失效而 SIGABRT 的问题：只对无状态节流子进程直接终止。两处均为收尾健壮性修改，不改变运动限值或保护阈值。

`observed-fail`，完整五目标。`20261219-195855-native` 使用原 0.10 m/s、0.40 rad/s 配置，自主完成目标 `(1.19, −0.75)` 和 `(0.54, −0.90)`（到达日志位置约 `(1.08, −0.68)`、`(0.62, −0.94)` m），向 `(1.41, 1.75)` m 行驶时驱动撤销使能。最后非零串口指令为 `vx=0.080 m/s, wz=−0.370 rad/s`；驱动记录 `disarmed reason=invalid scan_ok=1 volts=11.973 gyro=−0.70953 vx=0.061 wz=−0.765`，`/ascend_r550_driver/enabled` 触发主程序 `driver reported disabled` 并收尾。该轮保存的融合地图为 224×300 格、0.04 m，已知 21360 格（约 34.18 m²），占用 2582 格、自由 18778 格；`final.bt` 11097 字节。未到 5 个目标，未进入返航。板端目录为 `docs/evidence/8T/driver/nav/20261219-195855-native/`。

`observed-pass`，返航分支单目标。为继续验证自动返航，把原 `0.10/0.40` 配置收紧到 0.07 m/s、0.22 rad/s、0.32 m 转弯半径和更低加减速后，会话 `20261219-201028-native` 在当前位置作为本轮 `home`。它自主完成目标 `(−0.70, −0.50)` m（到达日志位置约 `(−0.60, −0.49)` m），日志依次出现 `teaching observation goals completed 1`、`end exploration_paused`、`returning to start`、`returned to start`；返航从约 `(−0.61, −0.49)` m 指向捕获的 `(0,0)` 位姿，Nav2 动作状态成功。未独立测量最终残差，不能把动作成功写成亚厘米返航精度。1715 条串口发送全部在 `vx∈[-0.050,0.070] m/s`、`wz∈[-0.220,0.220] rad/s` 内，末帧为零，无 `disarmed`/`stale_*`；融合地图 270×233 格、已知 20386 格（约 32.62 m²）、占用 2021 格、自由 18365 格，`final.bt` 8665 字节。该轮收尾曾因 `slam_scan_throttle` SIGABRT 返回非零退出码，随后已修复，尚待再跑一次干净的退出码 0 复验。

`observed-fail`，降速后的完整五目标。会话 `20261219-201304-native` 按相同保守配置完成第 1 个目标（约 `(−0.04, 0.41)` m），向 `(−0.57, 0.03)` m 行进时再次 `disarmed reason=invalid scan_ok=1 volts=11.934 gyro=0.68555 vx=−0.054 wz=0.684`。故障前最后一个非零指令只到 `vx=−0.050 m/s, wz=0.158 rad/s`，实际角速度反馈却约为指令的 4.3 倍并越过既有 0.65 rad/s 保护。此次收尾日志只出现预期信号退出，确认收尾修复未掩盖 `driver reported disabled`。该轮融合地图 234×228 格、已知 17143 格（约 27.43 m²）、占用 1619 格、自由 15524 格，`final.bt` 5861 字节；仍在第 1 个目标后失败，未返航。结论：**单纯降低 ROS 角速度上限没有解决实车角速度超调，不能通过放宽驱动保护继续跑。** 下一步应先取得连续的“指令—轮速—IMU 航向角速度”同步记录，定位下位机速度环、编码器反馈或机械/地面因素，再决定是否调参；本页不把下位机 PI 或固件认定为已确认根因。

桌面显示使用仓库内 `ros2/rviz/run_live.sh` 和已有 Docker 镜像；在上述实车运动中实际建立了 `r550-live-rviz` 容器，日志收到并绘制实时 `/map`、激光和局部代价地图，软件渲染有少量 TF/队列丢弃警告。会话保护停机后传感器和导航节点按设计退出，RViz 只保留最后一帧；查看离线结果可使用 `tmp/case6-map-view/show.py` 的保存地图方式，不应把停止后的空白或静态画面误认为驱动未启动。

`182537-native` 记录的实际最终同批数据为命令 `vx=0.030 m/s、wz=-0.090 rad/s`，反馈 `vx=0.058 m/s、wz=-0.746 rad/s、gyro=-0.70127 rad/s`，电压 11.177 V。驱动触发既有陀螺门限并写零。真实反馈与发送指令不同，能够证明超调现象；不能单凭该记录断言 PI 增益、积分残留、速度死区或传输重发中的哪项为终极根因。最新 0.40 rad/s 方案的同类反馈尚待采集。

该会话保存了 147×250 格、0.04 m 分辨率的融合地图，13878 个已知格（约 22.20 m²），817 个占用格、13061 个自由格；`final.bt` 为 2972 字节。板端及本地复制文件 SHA-256 一致：融合 PGM 为 `6689eb3ca9336c08c35e826cea028e0b99cfda1cc285a22574912833ac2c0deb`，BT 为 `908e3f5f5d89b4ecf967803900f846720a549ec0b7687d267a5024bea4b68f54`。本地临时查看副本位于 `tmp/case6-map-view/`，以板端报告目录作为原始证据位置；已知面积也不能代替五目标或房间覆盖率。

## 恢复连接和继续测试

先根据 MAC 确认当前 IP，再使用本机已有的 310B SSH 调试配置。上次连接中断后的车辆状态须由现场人员核实；接手时先检查是否仍有原任务和串口占用，若仍在运行先通过原任务的 `--stop` 停止并确认驱动停止。保存最后一次日志、系统启动信息和 USB 设备枚举，确认是无线断链、整板重启或者其他进程故障。不要在证据缺失时直接重装 ROS 或替换 CANN。以下命令在恢复 SSH 后运行。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1

date
uptime
last -x | head -10
ls -l /dev/wheeltec_controller /dev/wheeltec_lidar
fuser /dev/wheeltec_controller /dev/wheeltec_lidar
pgrep -af native_room.py
tail -80 docs/evidence/8T/driver/nav/20261219-183402-teaching-5-goals/session.log
sha256sum ros2/external/room_driver/install/lib/ascend_r550_driver/r550_driver
```

根据当前状态读取 `journalctl -b -1 -k`、`journalctl -b -1 -u NetworkManager`（前一启动日志可用时）和最近会话子目录。如果新旧启动时间可比，结合板端日志判定故障；无线不通且 UART 未接入时无法获得运行期间 CPU/温度/串口等证据。若二进制哈希与上表匹配且工作树配置已经同步，直接复用现有构建。只有源文件变化或二进制不匹配时，才在停止导航、相机和点云后单线程重建。

教师将车放在教学起点，确认现场监管及可用的紧急断电手段后，在同一个板端会话启动完整任务。任务开始后使用 Nav2 自主探索和返航。若场地内没有五个可达前沿，记录实际成功目标及提前结束原因。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --rgbd --depth-width 320 --depth-memory \
  --explore-radius 5.0 --max-explore-goals 5 --supervised
```

在电脑 WSL 的案例目录中启动 Docker RViz2，地址按恢复后的 IP 替换。模型、相机和雷达坐标详见[传感器模型文档](12-r550-sensor-model-and-rviz.md)。

```bash
cd /mnt/d/Github/Ascend310/samples/case6
bash ros2/rviz/run_live.sh HwHiAiUser@192.168.1.116 \
  -i ~/.ssh/ascend310b_ed25519 -o ServerAliveInterval=5 -o ServerAliveCountMax=3
```

接手时优先检查会话日志和异常事件，RViz2 由现场人员观察。`native_room.py --stop` 由另一个激活 `ascend` 的终端执行，软件停止不替代独立的硬件断电。不要为一次正常探索反复人工发送固定距离、固定角度的运动消息。

## 完整工作流的验收与教材更新

| 验收项目 | 必需证据 | 当前状态 |
| --- | --- | --- |
| 自主探索 | 同一个 SLAM 会话中五个不同成功动作 UUID；无人工逐段运动指令；日志 `teaching observation goals completed 5` | 5 m 与 3 m 会话均通过；各发生一次受控暂停/恢复，无人工逐段运动指令 |
| 返航 | 启动位姿已捕获；探索暂停后发送独立启动位姿目标；Nav2 成功并记录 `returned to start`；核对最终 TF 和实际回到起点的情况 | 两轮均 `returned to start`；最终估计残差分别 0.183 m、0.155 m，未做外部测量 |
| 地图保存 | `final.pgm/yaml`、`final_fused.pgm/yaml`、`final.bt` 可解析且非空，保存路径和 SHA-256 一致 | 两轮均保存原始/融合二维图、OctoMap 和运动遥测，大小和哈希见下 |
| 实车运行 | 记录原生规划恢复结果、控制和里程计反馈、停止状态及最终退出码（0） | 两轮均记录命令、轮速、陀螺和恢复过程，最后写零且串口释放；外层 shell 退出码未单独落盘 |
| 实时显示 | RViz2 同时接收二维地图、TF、小车模型、激光扫描、点云及三维地图 | `run_live.sh` 在实车运动中接收到雷达、融合地图和局部代价地图；软件渲染存在少量丢帧/TF 时间差警告，3 m 结果另以保存地图方式显示 |
| 环境完整性 | 保留现有 CANN 和 conda；记录版本、源码差异、构建和运行报告 | 本晚仅安装禁电检查前已列出的构建依赖、同步脚本/配置；未升级 CANN、驱动固件或重建 conda；工作树仍未提交 |

完整通过后将同一次运行的路径、目标计数、返航精度、二维地图统计、三维地图大小及性能数据补充到本页和[验证与限制](09-validation-and-limitations.md)，在[案例 6 教材](../../../src/experiment/case6.md)增加简洁的教学流程与实测结果，继续保留各时期失败记录。当前教材仍以已经验证的纯激光雷达和深度相机实测内容为主，由接手测试人员在完整通过后完成教学结果部分。

## 受控暂停恢复与最终实车结果

`observed-pass`。2026-12-19 晚完成如下改动并在板端禁用电机回归 `20261219-202257-native-check`：退出码 0，1163 条发送记录全零，`motion_trace.csv` 有 2383 行（`cmd` 190、`odom` 1106、`imu` 1087）。`native_room.py` 记录 `/room/smoothed` 命令、`/odom` 底盘轮速反馈和 `/imu/data_raw` 原始陀螺的 CSV 遥测；订阅已有原始数据，不改控制量。驱动失能时不再直接销毁会话：暂停 explore_lite 并等待当前导航动作取消，轮询 `clear_fault`（要求三帧零反馈、反馈新鲜、距最后运动命令至少 1 s），经 `/room/smoothed` 送零、重新选择导航轴和使能后恢复；同一探索会话最多恢复 3 次，超过、清除失败或重使能失败仍报错退出。保护阈值 `0.65 rad/s` 未放宽，原收尾信号分类和 `*_throttle` 清理修复保留。

`observed-pass`，完整 5 m。`20261219-202521-native` 从 `(0,0)` 开始，`--explore-radius 5.0 --max-explore-goals 5`，记录约 228.26 s。平滑器命令始终在 `vx∈[−0.050,0.070] m/s`、`wz∈[−0.220,0.220] rad/s` 内；原始反馈峰值约 `|wz|=0.697 rad/s`、`|gyro|=0.676 rad/s`。约 85.2 s 处出现一次角速度越限，驱动记录 `disarmed reason=invalid scan_ok=1 volts=11.882 gyro=−0.65784 vx=0.056 wz=−0.691`，随后停车回零；主程序只恢复 1 次（`driver protection detected; pausing 1`、`driver protection resumed 1`），恢复后到结束 `|gyro|≤0.506 rad/s`、`|wz|≤0.540 rad/s`。Nav2 记录 5 个目标成功，日志 `teaching observation goals completed 5`、`end exploration_paused`、`returning to start`、`returned to start`；返航从约 `(1.30,0.47)` m 回到记录的 `(0,0)`，最终 TF 位姿 `(0.170,0.068)` m，残差 **0.183 m**。原始 SLAM 栅格 224×309、0.04 m，已知 25003 格、自由 22690、占用 2313；融合栅格已知 25586 格（约 40.94 m²）、自由 20356、占用 5230。`final_fused.pgm` SHA-256 `9bce4c1da9a06ed78f206fe31ebdc1fcc95612cc409d0fae80637973f99fab85`，`final.bt` 21115 字节、SHA-256 `4acb3b999ca325f4f865d9ee26da894d3ec795170e262a3a5def6254bdf2ab74`；`motion_trace.csv` 10168 行、328381 字节，SHA-256 `fcf9426d343dbfe147bed3fe732aa52f4161fe06ac1337ed6de406403049a3ce`。

`observed-pass`，完整 3 m 缩小范围。`20261219-203113-native` 从 `(0,0)` 开始，`--explore-radius 3.0 --max-explore-goals 5`，记录约 208.96 s。命令范围保持 `vx∈[−0.050,0.070] m/s`、`wz∈[−0.220,0.220] rad/s`；原始 IMU 陀螺范围约 `[−0.714,0.451] rad/s`，约 74.4 s 处两个采样超过 0.65 rad/s 后触发一次 `disarmed reason=invalid ... gyro=−0.699405 vx=0.059 wz=−0.727`；受控暂停/恢复 1 次成功后，约 8 s 后 `|gyro|≤0.527 rad/s`，到结束未再 invalid。Nav2 记录 5 个探索目标加 1 个返航目标成功，日志 `teaching observation goals completed 5`、`end exploration_paused`、`returning to start`、`returned to start`；返航从约 `(0.33,1.08)` m 回到记录的 `(0,0)`，最终 TF `(0.117,0.103)` m，残差 **0.155 m**。融合栅格 128×266、0.04 m，已知 20456 格（约 32.73 m²）、自由 16815、占用 3641；原始 SLAM 已知 19624 格、自由 17940、占用 1684。`final_fused.pgm` SHA-256 `cff68bd2edfcf40ebf7633f6766105313a6d6b1dfd309792926f38b76a807177`，`final.bt` 15173 字节、SHA-256 `f2c6c14ae105b6d423d26c901990b7088fb1d55fb778bfebec69c5aa31ae363a`；`motion_trace.csv` 10181 行、330935 字节，SHA-256 `ed61db5b9e45068a94c198fc6c47ee8fe11e1708098bfec542370d9a963ac6e4`。

两轮均通过有人监护测试，驱动自身保护仍保留，且仅凭“5 个目标成功”不能声称整个房间已经无盲区覆盖；运动残差是 SLAM/TF 估计值，没有外部真值。两轮会话的正常结束证据为 `RUNNING` 标记移除、地图落盘、`cleanup signaled ...` 仅为无状态节流进程与 `depth_camera` 的预期信号，无异常栈或 `cleanup exit`；外层 `timeout` 的 shell 退出码未单独落盘，不把该项写成独立测量值。3 m 结果在桌面 Docker RViz 中保存查看；5 m 与 3 m 的原始报告均在板端 `docs/evidence/8T/driver/nav/`。

## 2.5 cm 单分辨率实车探索与返航切换故障

`observed-fail`。`20261219-220626-native` 使用 2.5 cm 板端 OctoMap，探索半径 5 m、目标数量 5。Nav2 成功到达 `(0.44,-0.52)`、`(0.96,-1.64)`、`(-0.12,-1.42)` 三个目标。期间底盘先后三次报告 invalid 并暂停恢复，其中两次记录的角速度反馈分别为 0.672、-0.697 rad/s。第三次恢复时 `native_room.py` 仍读取上一次的 `exploration_paused` 状态，提前退出探索循环。返航目标 `(0,0)` 已发给 Nav2，但约 1.8 s 后 explore_lite 又提交 `(1.10,2.30)` 新探索目标，导致目标抢占和返航失败。最终退出码为 1，底盘已停止、串口已释放。5 个目标和自动返航没有完成。融合地图已知 24706 格（39.53 m²），三维地图正常保存，资源实测见[文档 14](14-r550-hybrid-3d-mapping-optimization.md#25-cm-单分辨率自主探索实车观测)。

修正 `native_room.py` 的任务协调逻辑。每次恢复探索后等待一次新发布的 `exploration_in_progress` 状态，避免旧暂停消息结束任务；任务数量达到上限时停止探索器进程，等待 Nav2 当前动作结束后再发送返航目标，避免两个客户端竞争。保留原有 Nav2 运动控制及配置。局部逻辑回归验证旧暂停、新暂停均不能确认恢复，新的恢复状态可以确认，缺失确认时返回错误。已有三项建图契约测试通过，本地和板端 Python 语法检查通过。修订源码 SHA-256 为 `a32298bedc971e2b0be39df50774921dfc846117d9a9987bd8b308b165c7f88e`，已同步到板端并核对一致。依据用户指令本轮不再启动电机，修正后的动态返航尚未实车验证。

修订后用户将车回到原点，`20261219-221415-native` 实车回归 `observed-pass`。成功探索五个目标，依次为 `(1.38,-1.64)`、`(0.26,-1.67)`、`(0.69,1.01)`、`(0.51,0.64)`、`(0.47,0.96)`。三次驱动保护恢复后均继续探索，三次 Nav2 目标失败后重新规划。日志明确记录 `teaching observation goals completed 5`、`end exploration_paused`、`returning to start`、`returned to start`。返航从 `(0.42,0.90)` 到 `(0,0)`，最终 TF `(0.138,0.065)`，残差 0.153 m。返航阶段未出现探索目标抢占。原始地图 223×310、0.04 m、已知 26303 格；融合地图已知 27327 格、自由 21289、占用 6038，即已知面积 43.72 m²。2.5 cm OctoMap 保存 131099 B，板端平均 CPU 21.94%，其余资源、哈希及原始报告见[文档 14](14-r550-hybrid-3d-mapping-optimization.md#25-cm-五目标自主探索与返航验收)。最后七条写出帧为零，底盘串口释放、`RUNNING` 清除、退出码 0。仍存在间歇 TF 外推和三次角速度过限记录，未宣称动态导航毫无异常或全房间完全覆盖。

## 双分辨率高清三维支路联跑

本节保留此前双端对照实验。案例教学主线按教师要求采用板端单一三维地图，静止对照 5 cm 与 2.5 cm 均正常退出且没有非零底盘帧，2.5 cm 选作精细建图教学实验。其 OctoMap 平均 CPU 10.48%、导航点云实测 6.95 Hz、无线平均发送 1.221 Mbit/s，详细数据及 `--octomap-resolution` 入口见[文档 14](14-r550-hybrid-3d-mapping-optimization.md#单分辨率-5-cm-与-25-cm-板端实测对照)。5 cm 的 5 m 与 3 m 实车工作流及 2.5 cm 的 5 m 实车工作流均已经通过。接手时使用标准 `run_live.sh` 读取板端地图，正式教学显式选择 `--octomap-resolution 0.025`。

`observed-pass`。2026-12-19 20:58–21:03 在同一台 R550 上按[三维建图优化方案](14-r550-hybrid-3d-mapping-optimization.md)执行 `20261219-205823-hybrid-nav3m` → `20261219-205824-native`：`--depth-width 320 --hybrid-3d --hd-depth-hz 6.0 --rgbd --depth-memory --explore-radius 3.0 --max-explore-goals 5 --supervised`。320×240 深度及 80×60 导航点云保持不变，增加 5.18 Hz（请求 6 Hz）压缩深度支路；板端 5 cm OctoMap、SLAM、Nav2 与返航继续独立运行。Nav2 完成 5 个目标并 `returned to start`，最终 TF 位姿 `(0.205, −0.083)` m，残差 0.222 m；全程 **0 次 invalid、0 次受控暂停**，原始陀螺范围 `[−0.502, 0.609] rad/s`，末帧为零。电脑端 1527 帧解码成功、0 失败，独立 2.5 cm `/desktop_octomap` 保存 `desktop_final.bt` 78631 B（接收时 340476 节点，写出 207964 节点，SHA-256 `859efddfd3a1dc1367d0bfc1f0f106412c455441a97310521820ee619e151628`）。完整实现、资源/网络数字、已知丢弃帧与未执行的矩阵项见方案 14。
