# 案例 6 测试与调试问题台账

本页只保留当前有用的故障结论和仍然开放的边界；逐轮原始日志不再随仓库复制。后续新增问题按 `CASE6-ISS-YYYYMMDD-NN` 追加，写明环境、复现、证据和回归。

## 环境与证据口径

- 实车证据：Orange Pi AIpro 8T（Ascend310B4 / 8T）、Ubuntu 22.04 arm64、ROS 2 Humble、M10P 2D 雷达、轮趣 R550 差速底盘。20T 未验证。
- 地图会话：本轮 晚恢复连接后完成禁电自检、低速单目标返航分支和两次受控恢复的五目标实车。5 m 与 3 m 会话均完成 5 个探索目标并自动返航，各触发一次角速度保护并由主程序暂停/恢复后继续。最新结果与证据索引见[融合自主探索、三维建图与自动返航验收](13-r550-fused-navigation-handoff.md)。
- 板端原始日志在 `~/Ascend310B/samples/case6/docs/evidence/8T/driver/nav/<会话>/`，包括各节点日志和 `final.pgm/yaml`；这些原始产物不随仓库复制，文档只保留统计和结论。
- 状态用语：`resolved` 表示根因已确认且回归通过；`mitigated` 表示通过配置/边界降低风险；`open` 表示仍需处理。

## 当前问题

| 编号 | 状态 / 层级 | 现象与根因 | 处理 / 回归 |
| --- | --- | --- | --- |
| `CASE6-ISS-20261221-06` | open / 板卡、系统与通信 | 优化版本启动融合静态导航时两次失联，独立相机/NPU 通过，联合感知启动后另两次失联。末次现场报告系统指示灯全部熄灭并人工重启。实际故障层级仍待低层日志确认。 | 已完成 SD 卡、内存、SSH 及独立相机/NPU 隔离检查；增加回环限制、显示转发有界队列和流量统计。暂停组合和实车运动测试，详见下节。 |
| `CASE6-ISS-20261221-04` | mitigated / 快速巡航 | 取消闲置探索器后，碰撞监控在零速期间停止发布，转向服务的中性握手失败，底盘保持零速。 | 将零速停止发布时限延长至 60 s，并要求使能后新零速消息。最终低频移动会话 `20261221-151641-native` 双目标与返航通过。 |
| `CASE6-ISS-20261221-05` | mitigated / 定位时延 | 3 Hz 几何和 0.25 Hz 语义移动时触发 2 s 位姿新鲜度保护，停止且未返航。 | 保留保护，降至 2 Hz 几何和 0.125 Hz 语义，初始转向增加角度取消条件，最终低频会话通过。后续应在固定输入下继续降低板端资源占用。 |
| `CASE6-ISS-20261221-01` | mitigated / 巡航和返航 | 快速转向与观测点等待期间未读取 RETURN，定位停止更新时还可能复用旧边界位置。 | 观测时响应提前返航，等待取消结果。条带位姿超时停止，回正缺少稳定 IMU 时报告失败。需实车复测。 |
| `CASE6-ISS-20261221-02` | mitigated / 雷达输入 | 半圈扫描可能仍有 100 束有效回波。 | 驱动增加整圈角跨度校验，虚拟串口已验证半圈拒绝和恢复完整扫描后重新选择。局部遮挡、碰撞节点的 TF 失效仍为开放项。 |
| `CASE6-ISS-20261221-03` | open / 资源竞争 | 旧 EMSANet 实车轮次中 17 次尝试有 11 次过期。 | 缩减图像缓存、复用网格索引、快速路线跳过前沿进程。新版本板端更新率和资源占用待测，详见[发布审查](11-release-readiness.md)。 |
| `CASE6-ISS-11` | mitigated / resource contention | `run-065-native` 与同板 ESA-Net ATC 模型转换进程并行，内存和 CPU 竞争引发速度指令断流、深度点云超时；OctoMap 服务响应 13.85 s 超出原来保存超时。 | 用户重启板卡、终止转换后，保存超时改为 45 s 且检查文件非空。`run-067-native` 五目标、九个返航动作及 2.5 cm 三维保存成功，退出码 0。导航实测期间避免并行 ATC 等重负载，详见[融合复测](16-r550-lidar-rgbd-comparison.md#统一返航策略的融合复测)。 |
| `CASE6-ISS-10` | resolved / return coordination | 纯雷达首次五目标成功后返航受阻，Nav2 前进/倒车恢复超时；第三轮在返航途中的真实角速度保护后直接退出。 | 使用探索期间的实际地图位姿组织返航经过点；统一两种模式代价地图更新频率；返航复用探索的驱动故障取消及恢复逻辑。`run-064-native` 五目标及六个返航动作通过；`run-067-native` 融合五目标及九个返航动作通过，并实车触发一次返航故障恢复。见[详细对照](16-r550-lidar-rgbd-comparison.md)。 |
| `CASE6-ISS-09` | resolved / task coordination | 2.5 cm 五目标会话在第三次驱动恢复时误读旧 `exploration_paused`，提前发出返航动作，又被 explore_lite 新目标抢占。日志 `return navigation failed`，退出码 1。 | 等待新的恢复状态，返航前退出探索器并确认导航动作空闲。局部状态回归与板端语法检查通过；`run-056-native` 经三次保护恢复完成五目标和自动返航，退出码 0。详见[返航切换故障](13-r550-fused-navigation-handoff.md#25-cm-单分辨率实车探索与返航切换故障)。 |
| `CASE6-ISS-08` | resolved / cleanup | 低速单目标返航成功后的收尾以退出码 1 结束：`slam_scan_throttle` 在 SIGINT 处理 rclcpp 上下文失效后 SIGABRT（-6）；更早禁电检查还把超时后被 SIGTERM 结束的 `depth_camera`（-15）误报为失败。根因：Humble `topic_tools/throttle` 收尾竞态与过严的退出码分类。 | 只对实际发送过的信号对应退出码免除误报；只对无状态 `*_throttle` 进程直接终止。`run-038-native-check`、`run-042-native-check` 均退出码 0；5 m `run-043-native` 和 3 m `run-044-native` 均正常落盘、清除 `RUNNING`，收尾日志只有预期 `cleanup signaled ... -9/-15`，无 `cleanup exit` 或异常栈。外层 timeout 的 shell 退出码未单独落盘。 |
| `CASE6-ISS-07` | open / device-network | `run-037-teaching-5-goals` 任务启动后约 45 s SSH 超时、ARP 未找到板卡。失联原因仍 unknown，不能判定为重启、无线断链或运动异常。 | 重新上电后核对设备标识，通过已有授权密钥恢复 SSH 连接。随后禁电与实车会话一直在线到驱动主动失效；此前那次根因未确认，见[最新状态](13-r550-fused-navigation-handoff.md#最新验收状态)。 |
| `CASE6-ISS-06` | mitigated / driver | `run-036-native` 命令约 `0.030 m/s, −0.090 rad/s` 时反馈 `wz≈−0.746, gyro≈−0.701`；原 0.40 档 `run-039-native` 命令 `0.080 m/s, −0.370 rad/s` 时 `gyro=−0.70953, wz=−0.765`；降速到上限 0.22 后，`run-041-native` 最后非零命令仅 `−0.050 m/s, 0.158 rad/s`，反馈仍 `vx=−0.054, wz=0.684, gyro=0.68555`。超调可重复，单纯降低 ROS 上限未消除；下位机速度环、编码器反馈或机械因素是 hypothesis。 | 已实现有界受控恢复并记录 `motion_trace.csv`：驱动失能后先暂停并等待反馈静止，`clear_fault`、零命令握手、重新选择并 `enable`，最多 3 次，超过或清除/重使能失败才退出。5 m `run-043-native` 和 3 m `run-044-native` 各在 1 次 invalid 后恢复成功，随后完成 5 个目标并自动返航；恢复后未见再次越限。未放宽 0.65 rad/s 保护，也不把根因写成已修复。 |
| `CASE6-ISS-05` | resolved / middleware | `run-035-native` Cyclone DDS 报 `Failed to find a free participant index for domain 90`，驱动创建节点失败，根因 confirmed。 | 设置 `ParticipantIndex=auto`、`MaxAutoParticipantIndex=40` 后全部节点激活；`run-043-native`（5 m）和 `run-044-native`（3 m）完整自主探索到返航未再出现 DDS 索引错误。 |
| `CASE6-ISS-04` | mitigated / performance | `run-032-native` 与 `run-033-native` 控制指令超时，`run-034-native` 出现约 250 ms 串口写帧间隔及反馈超时；TF 阻塞和 CPU 调度竞争是 hypothesis。 | 深度、雷达建图和 OctoMap 支路节流，缩短 RPP TF 查询，EKF TF 偏移，驱动独立 CPU，Cyclone DDS。本轮 `run-036-native` 无命令/反馈超时停车，仍有短暂 TF 外推失败和实际运动异常，长期稳定性未通过；详见[关键会话](13-r550-fused-navigation-handoff.md#关键实测记录)。 |
| `CASE6-ISS-03` | open / safety | 融合导航会话 `run-011-native` 期间用户报告侧面或车轮撞到约 10 cm 高门槛。静止复查发现 320×240 深度流错误沿用 640×480 内参，导致点云空间偏移。另有前置相机侧方、后方视场限制。 | 已修正 IR 与深度分辨率配置，并将相机直连开发板独立 USB Bus 07。重启后 640×480 实测门槛区域 166 个障碍点全部对应局部代价地图的致命格，共 20 格，前向静止标记通过。侧向和动态避障仍待验收，未恢复运动。见[重启后的静止验收](05-r550-astra-s-rgbd-camera.md#重启后实际门槛静止验收)。 |
| `CASE6-ISS-02` | open / safety | 新 8T 会话 `run-004-native` 中，用户报告碰撞纸箱。碰撞监控曾三次短暂进入 Approach 又恢复，随后仍发送前进命令。停机后首轮 60 帧 M10P 扫描，前方 ±140 mm 通道最近点距轮轴 1.636 m。用户随后指出箱子位于右前方约 30 cm，高度可能与 220 mm 扫描面相近。第二轮静止采集 60 帧，直行通道最近点距轮轴 1.634 m，右前最近回波距雷达 0.768 m，全圈没有小于 0.75 m 的有效回波。箱体漏检已观察到，高度临界和距雷达 0.15 m 的量程下限为待区分的原因。碰撞瞬间原始扫描未记录，根因尚未闭环。 | 已停止导航，会话保存 `final.pgm/yaml`，驱动退出前写出三帧零速。第二轮复查数据为会话目录内 `collision_scan_result.json`。后续在静止状态验证不同箱体高度、距离的雷达覆盖，并开发深度相机补充障碍物观测。 |
| `CASE6-ISS-01` | open / board-stability | 新 8T 板运行 Docker/PCL C++ 构建期间多次 SSH、ICMP 同时失联，重连时 uptime 从零开始。曾在相机和点云并行运行时采用两路编译，重启后的根分区仍为可写，EXT4 错误计数 0；内核记录 APEI recoverable 硬件告警。上次启动的完整日志缺失，尚无法定位整板重启根因 | 先备份工程及环境清单，编译前暂停本案例占用资源的相机、模型、点云、导航和其他构建进程，保留 SSH、系统、CANN 和 conda；从单任务编译开始，超负载反复重启改用电脑端 ARM64 构建。真实板端回归仍待完成 |
| `CASE6-ISS-08` | open / safety | 低矮障碍（鞋、拖鞋、线缆、门槛、宠物等）低于约 0.15 m 扫描面时无回波；玻璃/反光/细薄物也漏检。没有高度与语义 | 结构性边界。清理场地、有人监护、可立即切断驱动；不能靠软件参数修复 |
| `CASE6-ISS-07` | open / safety | 当前只保留方向性 `FootprintApproach`，无全向 `BodyStop`；侧方/后方和不在预测方向内的近障碍没有全向停车区 | 已改为方向性保护以避免恢复死锁；保留 RPP 碰撞预测、代价地图和驱动保护。发布说明限定有人监护与净空，不能宣称安全自主导航 |
| `CASE6-ISS-10` | open / safety | Humble 扫描源过期或 TF 不可用时可能忽略碰撞源。驱动已检查扫描年龄、发布者、有效束数和整圈角度跨度，仍缺少碰撞监控器有效观测的闭环反馈。 | 保持现场监护并可立即切断驱动。需补有效观测心跳、局部遮挡与 TF 故障注入测试。 |
| `CASE6-ISS-11` | open / test | 最新换向停稳、空前沿暂停、活动目标超时取消已完成构建，但尚未做有人监护实车回归 | 发布前在封闭场地短时低速复测并记录日志；不能把旧 5 目标会话当作新二进制的运动证据 |
| `CASE6-ISS-12` | open / release | 工作树尚未形成固定提交；驱动/探索器/文档/证据的组合无法从公开 commit 固定复现 | 按范围提交，再从干净 clone 重建；保存二进制哈希与 CTest 输出 |
| `CASE6-ISS-13` | mitigated / safety | 停止余转、起转延迟和左右响应差异不稳定；原地旋转无可靠固定提前量 | 仍禁用原地旋转，`Spin` 不进入行为树；只允许前进/倒车弧线，必须低速监护 |

## 已修复并验证的问题

| 编号 | 状态 | 根因 | 修复与验证 |
| --- | --- | --- | --- |
| `CASE6-ISS-01` | resolved | 换向只要求三帧零反馈（约 150 ms），早于实车约 0.7–0.8 s 起步响应，轮子尚未动就被判为停稳 | 增加距最近非零命令至少 1 s 的静默门限；`test_serial`、`room_axis`、`calibration`、`control` 通过，CTest 7/7 |
| `CASE6-ISS-02` | resolved | Humble `empty_pose` 默认四元数 `w=1`，旧哨兵判断失效；TF 失败时位姿被当成 `(0,0,0)` | 设 `empty_pose.w=0` 并检查 TF 年龄；日志 `Skipping stale frontier pose` 时跳过选点 |
| `CASE6-ISS-03` | resolved | 非零命令后首帧反馈前即允许反向 | 成功写出非零命令即清零静止计数；该项再由 1 秒门限补强 |
| `CASE6-ISS-04` | resolved | 串口部分写超时后关闭阶段从帧头重发零速导致失步 | 保存未完成帧偏移并先续写；`serial` CTest 与关闭测试通过 |
| `CASE6-ISS-05` | resolved | 驱动写零失败未被启动器感知 | 驱动返回 2；`native_room.py` 检查子进程退出码并做终止/强杀收尾；`shutdown` CTest 通过 |
| `CASE6-ISS-06` | resolved | SLAM 占用执行器使 TF 长时间不更新；控制器 0.3 s 容忍和 1 Hz 处理间隔不够 | TF 容忍 2.0 s、`failure_tolerance: 2.5`、控制器 10 Hz；SLAM 最小时间间隔 0.5 s、地图更新 4 s、最大距离 6 m；`214657` 会话 TF 外推 0 次、5 目标成功 |
| `CASE6-ISS-14` | resolved | 碰撞监控全向 `BodyStop` 与恢复 `BackUp` 互锁；代价地图起点变致命占用 | 删除 `BodyStop`，仅保留方向性 `FootprintApproach`；`214657` 会话 0 次 `Robot to stop`，但仍不能证明无减速保护 |
| `CASE6-ISS-15` | resolved | `DUBIN` 只前进在角落起点无可行路径 | 回退 `REEDS_SHEPP`，`reverse_penalty: 10.0`；`214657` 会话 5 目标成功、`no valid path` 0 次 |
| `CASE6-ISS-16` | resolved | 导航轮速反馈 `|wz|` 尖峰被 0.80 阈值误判为 invalid，导致整轮退出 | 导航反馈上限放宽到 1.8 rad/s；陀螺 0.65 rad/s 独立检查保留 |
| `CASE6-ISS-17` | resolved | 空前沿分支仍发布 `EXPLORATION_COMPLETE` | 补丁改为 `stop(false)` 暂停；板端构建通过，但待实车边界复测 |
| `CASE6-ISS-18` | resolved | `goal_active_` 提前返回使 `progress_timeout` 超时分支不可达 | 活动目标期间保留恢复优先，超时后取消、黑名单并重选；板端构建通过，待实车边界复测 |

## 语义模型对照与导航接入问题（2026-12-20）

该历史实验环境为 Ascend310B4 / 8T、CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25；当时的模型来自实验仓库 revision `15eeab6874066ba90526e4426efafeb687e21d2c`，源码采用已记录哈希的 offline-bundle。现行模型统一从[教材公开模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6) 获取，使用 `python scripts/download_models.py --tier 8T --check` 离线核对。对照和联调记录位于[多模型感知实验](23-r550-semantic-navigation-integration.md)。

| 问题 ID | 状态与层级 | 复现、根因和处理 |
| --- | --- | --- |
| `CASE6-ISS-20261220-01` | resolved / environment | 停车对照脚本启用 `set -u` 后加载 CANN `set_env.sh`，未设置的 `LD_LIBRARY_PATH` 导致退出码 1。确认出错位置为环境脚本，加载期间暂时关闭 nounset 后七模型流程正常启动，首轮原始报告 `semantic-teaching-compare-20261220-01/`。 |
| `CASE6-ISS-20261220-02` | resolved / input contract | DFNet 在首轮固定位置没有 0.3–1.0 m 实测深度，十次请求报告范围错误（首轮 `dfnet/inference_measured.jsonl`）。用户在相机前增加近距离物体后第二轮十帧成功，根因为场景超出已测输入合同。DFNet 近距离补全质量仍需独立深度真值。 |
| `CASE6-ISS-20261220-03` | resolved / lifecycle | 首两轮停车比较结束后，`ros2 launch` 退出时 Astra S 的组件进程仍存活，原始 `esanet/camera.log`、第二轮 `dfnet/camera.log` 保存实际组件 PID。确认无关服务未运行并单独停止本次遗留组件。启动器改为隔离进程组，停止流程按本会话进程组先 SIGINT/TERM，必要时 SIGKILL，并检查成员退出。`semantic-teaching-cleanup-check-20261220-02` 的 5 秒 DFNet 回归有效输出 3 帧，退出码 0，全部 PID 文件标记已停止，实测无相机或雷达遗留。 |
| `CASE6-ISS-20261220-04` | resolved / IPC | 禁运动融合导航 `20261220-225157-native-check/semantic_worker.log` 显示 `OSError: AF_UNIX path too long`，ACL 模型已载入但绝对会话路径超过 Unix socket 长度，退出码 1。改用以案例目录为 cwd 的短相对 socket，`20261220-225323-native-check` 退出码 0，实际产生 DFNet 图像、语义点云与补全掩膜，驱动末帧为零速度。 |
| `CASE6-ISS-20261220-05` | resolved / TF and resource | `20261220-225323-native-check` 的 HTTP 快照发现 SLAM TF 比传感器采集晚约 0.7–0.8 s；部分帧有向未来外推错误。增加有限历史队列并择取已有对应采集时间 TF 的新鲜帧，避免反复选择尚无变换的最新帧。原始 native 子进程 PATH 缺 `/usr/local/sbin` 导致 NPU 抽样字段为空，资源采样增加板端 `npu-smi` 固定路径备选。`20261220-225622-native-check` 记录 20 帧、实际 0.471 Hz、退出码 0、资源字段恢复，实时快照无错误，驱动 1278 次发送均为零速度。慢 TF 条件下仍有端到端延迟，保持只读感知边界。 |

## 三维语义网格测试期间板端失联复查（2026-12-21）

`CASE6-ISS-20261221-01`（open / board-stability）。七种模型正式静态对照完成，追加 EMSANet 网格验证时 SSH 失联。用户随后手动重启板卡，并于约 09:17 更换 310B 独立电源的 Type-C 供电线。新启动 ID 为 `32f7e243-6da6-4481-8954-a4c106c88096`。因此本次启动 ID 变化证明人工重启已发生，原失联时整板状态仍缺少独立串口证据。

复查确认 `/var/log` 位于 tmpfs，无持久化 journal，pstore 为空。追加会话的两个 JSONL 文件出现尾部空字节，正常收尾记录缺失。最后完整资源记录显示整机 CPU 33.17%、可用 RAM 5184.38 MiB、NPU 内存 3591 MiB；未观察到内存耗尽。新启动后根分区为可写的 SD 卡 ext4，错误计数为 0，Wi-Fi 信号 −52 dBm（5 GHz，发送速率 434 Mbit/s）。

`npu-smi info -t health -i 0 -c 0` 实测代码 `80E3A203`（LPM 芯片电流采集异常）与 `80F18003`（DDRA RAS 内部配置异常）。黑匣子异常 `0xA6193215` 的日志包含 `Get soc current failed`、INA226 寄存器访问失败和 PMBus/DVFS 通信失败。当前启动 45 s 左右记录两次 APEI recoverable、MATA RAS `error_code=0x50e`，约 84 s 记录 LPM 异常，均在未运行案例推理时出现。现有证据支持板级电源管理、固件适配或内存可靠性路径继续排查，无法确定异常是否导致之前死机。NPU 已知 Alarm 本身不等于推理失败。官方[黑匣子异常类型说明](https://www.hiascend.com/document/detail/zh/Atlas%20200I%20A2/23.0.0/re/blackboxlog/log_022.html)将 `0x32` 定义为 LPM 异常。

板端原始快照保存于 `docs/evidence/8T/driver/nav/stability-20261221/`，包含 `current-boot-kernel.txt`、`npu-health.txt`、`lpm-bbox.txt`、`lpm-history.txt` 与连续监测记录。故障时的内核日志未保存，不将电流传感故障等同于实际欠压，也不将 RAS 配置错误等同于已确认 DDR 颗粒损坏。后续分阶段测试期间保持静止和已有驱动保护。

### 更换供电线后的分阶段验证

| 阶段 | 实测结果 | 证据 |
| --- | --- | --- |
| 空载 | 12 次约 10 s 间隔采样，同一启动 ID，最低可用内存 6322824 KiB，温度 47～50 ℃ | `idle-monitor.txt` |
| 单独 EMSANet | 15 次固定合成输入推理，约 4 s 间隔，全部完成并释放 ACL 模型。最低可用内存 5557500 KiB，ACL 耗时约 270～290 ms；此阶段未采集相机 | `npu-isolated.txt` |
| 单独 Astra S | 320×240 配准 RGB-D，50 s 话题速率采样最后窗口为深度 29.166 Hz、彩色 29.805 Hz，最低可用内存 6176240 KiB，组件进程确认退出 | `camera-monitor.txt`、`camera-depth-hz.txt`、`camera-color-hz.txt` |
| 完整静态网格及切换 | ESANet 15 帧、DROW3 59 帧、EMSANet 15 帧，各测量 60 s，均无推理错误和未发布请求，批次退出码 0。板端 CPU 均值分别为 38.51%、39.53%、40.71%，最低可用内存分别为 5170、5456、5086 MiB，NPU 内存峰值分别为 3528、3280、3637 MiB | `stability-post-cable/comparison.csv`，SHA-256 `af1a4f0f791cf7c7c97b77eeb1b0b261ad8b9243f32891da05e16b0bef21651d` |
| EMSANet 持续建图复核 | 再测量 120 s，30 次 NPU 推理，29 次成功发布，最后一帧在 ROS2 关闭时报告 publisher context invalid；批次退出码 0，CPU 均值 39.93%，最低可用内存 5085 MiB，NPU 内存峰值 3658 MiB，完整桌面网格累计 45815 个三角面 | `stability-post-cable-emsanet/comparison.csv`，SHA-256 `9aba88a5af3379d983f956c8fbffa37c6228fe196a4fd6002e6e2214225d7114` |

更换供电线后，09:18:33 再次出现可恢复 APEI/MATA RAS 0x50e，09:19:09、09:24:10 再次出现 LPM 电流采集异常，两次 LPM 间隔约 301 s。当时板卡仍在线且推理输出正常。这说明告警持续存在，当前负载下尚未复现死机，不能据此确认更换供电线消除了根因。厂家手册规定 AI Pro 的电源规格为 20 V PD、65 W，供电瞬态仍需要独立实测电压或串口现场记录才能确认。参见[开发板用户手册](https://orangepi.net/wp-content/uploads/2024/05/OrangePi_AI_Pro_v0.3.1.pdf#page=11)。

09:28:29 最终复查时板卡已运行约 15 min，更换供电线后约 11 min，启动 ID 未变化，静态组合负载合计 300 s。18 次主动 SSH 心跳（09:21:23～09:25:48）全部成功，其后的查询也成功。NPU 温度末次采样 60 ℃，可用 RAM 恢复至 6144 MiB，EXT4 错误计数仍为 0，无本次案例的传感器、推理、导航或底盘驱动进程遗留。`after-post-cable-kernel.txt` SHA-256 为 `27a34f9a94fc9c35f897dd507cd111c4c3247e5fac2871da46bdf11ef87b4853`，最终内核快照保留已有 RAS/LPM 告警。本次静态稳定性复核为 `observed-pass`，长期稳定性及运动负载尚未验证，供电线与故障的因果关系保持 `unknown`。小车未移动。

## 计数与证据边界

- `Goal failed` 与 `Failed to make progress` 不是同一计数：后者可由行为树恢复；`Goal failed` 是导航 action 终态。
- `collision_monitor.log` 中 `Robot to stop` 为 0 不能证明 `FootprintApproach` 没触发；`run-001-native` 有 1 条 0.370 s 扫描时间差警告。应同时看 `Robot to approach`、速度变化和警告。
- `final.pgm` 由 `native_room.py` 在收尾时把最后一次收到的 `/map` 导出，可能滞后最多 4 s；不是 SLAM 节点自己保存的最终地图。
- 地图已知格比例不是覆盖率；人工暂停、探索器暂停或没有可用前沿都不等于完成。

## 组合负载下的断连与系统指示灯熄灭

本轮（2026-12-21）在 310B4/8T 开发板同步八个优化源文件后执行禁电静态检查，`20261221-185804-native-check` 与 `20261221-190402-native-check` 均在 Nav2 激活阶段失联。两轮均在首次 RGB-D 网格数据生成之前结束，保留下来的串口发送记录为零速度。第二轮请求深度 15 Hz，Astra 驱动实际打印 640×480@30 Hz，未实现物理采集降频。用户恢复板卡后，启动 ID 改变，旧会话部分日志存在零填充且未正常关闭。末次实际感知桥接隔离测试期间，在尝试开启 RViz2 转发时连接再次失败，用户现场观察到系统指示灯全部熄灭后人工重启。本次任务未启动任何实车移动。

### 存储、内存及 Wi-Fi 状态

| 项目 | SSH 实测 |
| --- | --- |
| SD 卡与根分区 | `mmcblk1`，SD `SK64G`，59.5 GiB；根分区 ext4，已用 36 GiB、可用 21 GiB，inode 使用率 15%，挂载为读写 |
| 文件系统错误 | `errors_count=0`、`warning_count=0`；64 MiB 现有模型文件直接读取约 88 MB/s，完整 ESANet 文件 SHA-256 与登记值一致 |
| 内存 | 重启后可用约 6.2 GiB；故障前最后保存的资源样本仍有约 5.2 GiB 可用内存，无已捕获的 OOM 记录。128 MiB `memtester` 完成若干项目未见错误，60 s 超时后退出，未完成完整一轮 |
| Wi-Fi | 2.4 GHz，信号约 −48～−49 dBm，发送链路速率 87 Mbit/s；板端到网关 5/5 通、均值 4.56 ms，网卡 RX/TX 错误与丢包计数均为 0 |
| SSH | 禁用压缩传输 4 MiB，实际耗时 1.29 s（约 26 Mbit/s），传输后连接正常 |

SD 卡的完整介质寿命、全盘读写完整性、全量物理 RAM 和故障发生时的电压仍未验证。当前用户无系统日志组权限，`sudo -n` 需要密码，前次启动的内核日志和 pstore 未能通过 SSH 读取。重启使板端时钟短暂回退，网络时间服务随后校准。未取得足以判定硬件、电源或内核故障根因的日志。

### 逐项负载隔离

| 路径 | 结果 | 用户面 Wi-Fi 发送量 |
| --- | --- | ---: |
| `network-camera-only-retry-20261221` | 640×480，25 s，RGB 29.62 FPS、深度 29.10 FPS，正常退出 | 2585 B / 25 s |
| `network-npu-only-20261221` | ESANet 固定合成输入 15 次真实 ACL 推理成功，平均 221.79 ms | 2092 B / 15.95 s |
| `network-camera-npu-combined-20261221` | 相机连续 45 s，NPU 同时执行 15 次成功，平均 268.53 ms，启动 ID 未变 | 13073 B / 45 s |
| `network-bridge-esanet-20261221`（无 RViz2） | 实际相机、ESANet 和 Python 桥接成功发布五次，采样窗口 30 s 正常连通 | 3350 B / 30 s |
| 尝试连接 RViz2 后 | SSH 连接超时，板端 `mesh_capture.jsonl` 为 0 字节，现场系统指示灯全部熄灭 | 实际网格帧发送数为 0，故障前的总接口字节未取得 |

之前六轮成功的融合静态日志中，压缩 RGB-D 数据包的实际负载为 0.63～0.71 Mbit/s。单独相机测试实际以约 45 MB/s 的原始像素数据在板端本机通信，Wi-Fi 发送平均不足 1 kbit/s。上述事实支持优先检查板端局部工作负载、系统及供电稳定性，同时保留网络接口在异常负载下失效的可能性。当前无法将普通 Wi-Fi 带宽耗尽认定为根因。

### 通信与启动改进

- RViz2 只收一组选定话题，SSH 转发增加每话题最多一个待发送消息的有界队列；动态 TF 和静态 TF 按子坐标系合并。慢连接时用最新显示数据覆盖待发送旧数据，并记录分话题累计发送字节、覆写次数和最大写入耗时。旧的同步写入风险已通过电脑端队列单测处理，真实板端流量验证待完成。
- 静态感知和对应 SSH 转发显式使用 ROS 本机回环，导航内部原有回环路径继续使用。Nav2 启动完成后再启动 NPU 感知，底盘使能仍受原检查控制。此分阶段启动已同步板卡，完整融合回归尚未完成。
- 新增可选 `native_room.py --throttle-rgbd`，采用 ROS 2 节流器将送入 Python 感知桥接的彩色图像和深度图限制为 5 Hz 与 10 Hz，保留原始相机和实测深度导航链路。该选项尚未同步和实测，不能将计算出的输入流量减少当成板端性能结果。

上述隔离测试证据已同步本地案例证据目录。板卡恢复后暂停高负载任务；应在保持停车的条件下先确认稳定供电，并使用有线 SSH 与 Wi-Fi 对照或取得前次启动的内核日志，再进行新的组合与移动测试。

## 复测命令

```bash
cd ~/Ascend310B/samples/case6
python3 -B -m pytest -q tests
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
bash ros2/src/ascend_r550_navigation/build_room_driver.sh
bash ros2/src/ascend_r550_navigation/build_room_explorer.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py
```
