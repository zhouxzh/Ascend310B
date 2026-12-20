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
| `CASE6-ISS-10` | open / safety | Humble 扫描源过期或 TF 不可用时会忽略碰撞源；驱动只校验原始扫描年龄/发布者，没有监控器有效观测闭环；驱动也不校验扫描 FOV 完整性 | 当前作为已知边界并保持人工可断电；若用于更高安全等级，需补心跳/FOV 检查和故障注入 |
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

环境为 Ascend310B4 / 8T、CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25；模型来自实验仓库 revision `15eeab6874066ba90526e4426efafeb687e21d2c`，源码采用已记录哈希的 offline-bundle。对照和联调记录位于[多模型感知实验](23-r550-semantic-navigation-integration.md)。

| 问题 ID | 状态与层级 | 复现、根因和处理 |
| --- | --- | --- |
| `CASE6-ISS-20261220-01` | resolved / environment | 停车对照脚本启用 `set -u` 后加载 CANN `set_env.sh`，未设置的 `LD_LIBRARY_PATH` 导致退出码 1。确认出错位置为环境脚本，加载期间暂时关闭 nounset 后七模型流程正常启动，首轮原始报告 `semantic-teaching-compare-20261220-01/`。 |
| `CASE6-ISS-20261220-02` | resolved / input contract | DFNet 在首轮固定位置没有 0.3–1.0 m 实测深度，十次请求报告范围错误（首轮 `dfnet/inference_measured.jsonl`）。用户在相机前增加近距离物体后第二轮十帧成功，根因为场景超出已测输入合同。DFNet 近距离补全质量仍需独立深度真值。 |
| `CASE6-ISS-20261220-03` | resolved / lifecycle | 首两轮停车比较结束后，`ros2 launch` 退出时 Astra S 的组件进程仍存活，原始 `esanet/camera.log`、第二轮 `dfnet/camera.log` 保存实际组件 PID。确认无关服务未运行并单独停止本次遗留组件。启动器改为隔离进程组，停止流程按本会话进程组先 SIGINT/TERM，必要时 SIGKILL，并检查成员退出。`semantic-teaching-cleanup-check-20261220-02` 的 5 秒 DFNet 回归有效输出 3 帧，退出码 0，全部 PID 文件标记已停止，实测无相机或雷达遗留。 |
| `CASE6-ISS-20261220-04` | resolved / IPC | 禁运动融合导航 `20261220-225157-native-check/semantic_worker.log` 显示 `OSError: AF_UNIX path too long`，ACL 模型已载入但绝对会话路径超过 Unix socket 长度，退出码 1。改用以案例目录为 cwd 的短相对 socket，`20261220-225323-native-check` 退出码 0，实际产生 DFNet 图像、语义点云与补全掩膜，驱动末帧为零速度。 |
| `CASE6-ISS-20261220-05` | resolved / TF and resource | `20261220-225323-native-check` 的 HTTP 快照发现 SLAM TF 比传感器采集晚约 0.7–0.8 s；部分帧有向未来外推错误。增加有限历史队列并择取已有对应采集时间 TF 的新鲜帧，避免反复选择尚无变换的最新帧。原始 native 子进程 PATH 缺 `/usr/local/sbin` 导致 NPU 抽样字段为空，资源采样增加板端 `npu-smi` 固定路径备选。`20261220-225622-native-check` 记录 20 帧、实际 0.471 Hz、退出码 0、资源字段恢复，实时快照无错误，驱动 1278 次发送均为零速度。慢 TF 条件下仍有端到端延迟，保持只读感知边界。 |

## 计数与证据边界

- `Goal failed` 与 `Failed to make progress` 不是同一计数：后者可由行为树恢复；`Goal failed` 是导航 action 终态。
- `collision_monitor.log` 中 `Robot to stop` 为 0 不能证明 `FootprintApproach` 没触发；`run-001-native` 有 1 条 0.370 s 扫描时间差警告。应同时看 `Robot to approach`、速度变化和警告。
- `final.pgm` 由 `native_room.py` 在收尾时把最后一次收到的 `/map` 导出，可能滞后最多 4 s；不是 SLAM 节点自己保存的最终地图。
- 地图已知格比例不是覆盖率；人工暂停、探索器暂停或没有可用前沿都不等于完成。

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
