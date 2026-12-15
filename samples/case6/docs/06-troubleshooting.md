# 案例 6 测试问题记录

> 本文件是案例 6 的统一问题台账。昇腾视觉模型、树莓派和香橙派 R550 实车问题分别登记。

## 昇腾视觉模型测试环境

| 字段 | 值 |
| --- | --- |
| 测试日期 | 2026-10-23 |
| 开发板 | Orange Pi Ai Pro，Ascend310B4 / 8T |
| SoC / 档位 | Ascend310B4 / 8T |
| CANN / 驱动 | `.212`: CANN 7.0 / 23.0.0；`.249` 与 20T: CANN 8.0 / 25.2.0 |
| Python / 框架 | conda `ascend` Python 3.9.25；Torch 2.1.0、TorchVision 0.16.0、ONNX 1.19.1 |
| 模型 / revision | `models/resnet18_scene.pth/.onnx/.om`；ImageNet backbone + 随机 5 类头，无训练来源 |
| 输入与命令 | `python prepare_models.py --onnx-only`；ATC 使用 `TE_PARALLEL_COMPILER=1` |
| 原始证据 | ONNX `1×3×224×224 → 1×5`；`.212`/20T ATC success 且 `use_npu=true`；20T OM SHA-256 `5b4e080fcc1d294bd894614181aadd8173a06738cd6dbb1f8c76f4d79de5161d` |

## 问题索引

| ID | 状态 | 级别 | 首次发现 | 问题摘要 | 回归结果 |
| --- | --- | --- | --- | --- | --- |
| `CASE6-ISS-20261023-01` | `resolved` | `blocker` | 2026-10-23 | ATC 默认并行编译在 8T 上触发 OOM/整板失去响应 | `TE_PARALLEL_COMPILER=1` 后 `.212`/CANN7 与 20T/CANN8 均生成 OM 并通过 NPU 分类；脚本已固化该限制，`.249` 待恢复后复测 |
| `CASE6-ISS-20261214-01` | `open` | `blocker` | 2026-12-14 | R550 直行超程、倒车提前中止 | 已确认双向运动，往返精度未通过 |
| `CASE6-ISS-20261214-02` | `open` | `blocker` | 2026-12-14 | 短时转向无明显响应，Nav2 Spin 超调 | 已确认可旋转，角度未通过 |
| `CASE6-ISS-20261214-03` | `open` | `blocker` | 2026-12-14 | 雷达延迟与 RRT 单目标中止 | 已选点并取消，连续探索未验收 |
| `CASE6-ISS-20261214-04` | `resolved` | `blocker` | 2026-12-14 | 8T 的 APT 找不到 Humble 基础包 | 签名源生效，本机消息收发各 5 条 |
| `CASE6-ISS-20261214-05` | `resolved` | `blocker` | 2026-12-14 | 缺少 ackermann_msgs，首次补装遇到 dpkg 锁 | 补装后 rosdep 检查与 11 包编译通过 |
| `CASE6-ISS-20261214-06` | `resolved` | `major` | 2026-12-14 | 构建未完成时无法加载工作空间及雷达消息库 | 完整加载后动态链接通过 |
| `CASE6-ISS-20261214-07` | `open` | `major` | 2026-12-14 | 8T 建图转发中断与 RViz 丢帧 | 已恢复显示，队列丢帧待复测 |
| `CASE6-ISS-20261214-08` | `open` | `blocker` | 2026-12-14 | 8T 立柱回波与转向后近点 | 直行已分区，旋转净空未通过 |
| `CASE6-ISS-20261214-09` | `open` | `blocker` | 2026-12-14 | 8T 直行多次提前停车 | 已确认前进，单次 50 cm 未通过 |
| `CASE6-ISS-20261214-10` | `open` | `blocker` | 2026-12-14 | 8T 左转起步延迟与停车后续转 | 已确认原地转向，定角未通过 |
| `CASE6-ISS-20261214-11` | `resolved` | `major` | 2026-12-14 | 只读记录器中断监听时未打印摘要 | Humble 容器合成话题复测通过 |
| `CASE6-ISS-20261214-12` | `resolved` | `blocker` | 2026-12-14 | Nav2 默认导出后回读将未知格判为空闲 | 本次地图改用 r550.yaml，逐格差异为零 |

### CASE6-ISS-20261023-01：ATC 并行编译耗尽板端资源

首次在 `.249`（CANN 8.0 / driver 25.2.0）直接运行
`python prepare_models.py`，ATC 超过 600 秒仍未返回，随后 SSH 持续
`banner exchange` 超时，OM 未生成。改在 `.212`（CANN 7.0 / driver
23.0.0）复测，默认 ATC 被系统以退出码 `137` 杀死，日志显示多个
`ForkServerPoolWorker` 同时退出，属于编译并发内存压力。

限制 ATC 编译进程后，同一 ONNX 在约 144 秒成功：

```bash
TE_PARALLEL_COMPILER=1 atc \
  --model=models/resnet18_scene.onnx \
  --framework=5 \
  --output=models/resnet18_scene \
  --soc_version=Ascend310B4 \
  --input_format=NCHW \
  --input_shape=input:1,3,224,224
```

`prepare_models.py` 已通过 `setdefault("TE_PARALLEL_COMPILER", "1")`
固化该默认值。生成 OM 后，`.212`/CANN7 的合成道路图分类返回
`use_npu=true`；20T/CANN8 约 254 秒完成 setup/ATC，生成 22 MB OM
（SHA-256 `5b4e080fcc1d294bd894614181aadd8173a06738cd6dbb1f8c76f4d79de5161d`）
并返回 `use_npu=true`。该模型没有训练标签数据，置信度不构成场景分类质量
结论。`.249`/CANN8/8T 仍需恢复 SSH/串口后复测。

`setup.sh` 也已在 `.212` 实跑通过：它只激活 conda `ascend`、设置
`PYTHONNOUSERSITE=1`、加载 CANN，再执行 `python -m pip install -r` 和模型
准备。`requirements.txt` 已对齐统一环境的 Gradio 4.44.0、NumPy 1.26.4、
ONNX 1.19.1、OpenCV headless 4.10.0.84、Torch 2.1.0 和 TorchVision
0.16.0，避免 pip 尝试升级到未验证的 OpenCV 5。

## 树莓派 5 实车问题与回归条件

以下三项均来自 2026-12-14 的树莓派 5、R550 差速底盘、M10P、轮趣 Docker 环境和 ROS 2 Humble。算力档、CANN 和模型版本不适用。精确代码提交、Python 补丁版本、驱动版本、完整命令及进程退出码未记录。输入、动作终态和外部材料路径见[原车实测记录](11-r550-raspberry-pi-5-validation.md)。均未完成修复后回归，禁止将这些输入当作无人值守复现指令。

| 问题编号与层级 | 预期和现场观测 | 根因状态、临时处置与复测要求 |
| --- | --- | --- |
| `CASE6-ISS-20261214-01`，`task-quality` | Nav2 直行目标 8 cm，2.6 s 时限结束，停稳后 11.4 cm。另一次 20 cm 往返中倒车仅 4.73 cm，触发偏航保护 | `unknown`。已停车，未继续盲区倒车。分别记录首次响应与停车延迟，用独立测距复核里程计和最终距离 |
| `CASE6-ISS-20261214-02`，`task-quality` | 独立左转指令后里程计仅 0.065°。Nav2 Spin 目标 30°，雷达估计 41.46°且动作超时 | `unknown`。调整净空检查只改变发车条件。保持速度输出隔离，比较指令持续时间、轮速、IMU、雷达与外部角度，独立验证左右转向 |
| `CASE6-ISS-20261214-03`，`device` | RRT 单目标因运动限制取消。随后静止规划时雷达数据间隔最大 397 ms，超过 350 ms 超时设置 | `unknown`。未证实延迟导致取消。已确认停车并断开实车速度输出。先隔离运动检查扫描与 TF 时间差、取消链路，再单独验证受控停车 |

## 香橙派 AIpro 8T 的 ROS 2 安装与编译问题

环境为 Ascend310B4 / 8T、Ubuntu 22.04.3 arm64、CANN 8.0.0、驱动 25.2.0、系统 Python 3.10.12、Conda Python 3.9.25。输入为轮趣 Atlas 20260901 离线包，未使用推理模型。完整命令、输入哈希、版本与复核方法见[软件复现记录](12-aipro-8t-ros2-install-and-build.md)。以下 D 和 W 分别指该记录中的安装目录和源码工作空间。未保存首次失败的完整终端转录，保留错误摘要及复测日志。

| 问题与层级 | 触发条件和根因 | 处置与回归证据 |
| --- | --- | --- |
| `CASE6-ISS-20261214-04`，`contract` | 初始 APT 模拟报告 `Unable to locate package ros-humble-ros-base`，缺少 ROS 源已确认。另有 HTTPS 证书校验失败，具体证书链原因未知 | 使用校验签名的镜像源后安装成功。见 D 下的 `update.log`、`install.log`、`talker.log`、`listener.log`。原 HTTPS 端点未修复 |
| `CASE6-ISS-20261214-05`，`contract` | `rosdep check` 报缺少 `ros-humble-ackermann-msgs`，已确认是底盘声明的依赖。首次补装时另一 APT 进程持锁 | 等事务结束并设置锁等待时间，未删除锁。D 下 `nav-ackermann.log` 确认补装，W 下 `rosdep-check.txt` 确认依赖满足 |
| `CASE6-ISS-20261214-06`，`test-harness` | 编译中提前读取 `install/setup.bash` 时报文件不存在，仅加载系统环境时 `ldd` 找不到 `liblslidar_msgs__rosidl_typesupport_cpp.so`。确认工作空间环境尚未加载 | 等构建结束，依次加载系统与工作空间。W 下 `lslidar_driver_node.libs` 指向本次安装的消息库，未复制库或修改全局搜索路径 |

构建日志另有串口类型比较、可选 PCAP 功能和底盘整数转换警告。处理范围及硬件验收前待核实事项见[软件复现记录](12-aipro-8t-ros2-install-and-build.md)，没有把警告判为实车故障。

## 香橙派 AIpro 8T 接车后的故障与回归条件

四项均来自 2026-12-14 的 Ascend310B4 / 8T、CANN 8.0.0、驱动 25.2.0、系统 Python 3.10.12、Humble 与 R550 Diff。模型版本不适用。输入、只读检查与分段测量见[实车记录](13-r550-aipro-8t-motion-validation.md)。控制程序由 SSH 临时传入，没有固定发布提交。下列短语取自现场输出，运动脚本正常退出也可能表示保护停车。

| ID 尾号 | 复现条件与原始信号 | 原因判断、处理与回归 |
| --- | --- | --- |
| 07 | 启动实时转发后出现 `No live stream` 和 `NameError: name 'ages' is not defined`。恢复后另有 `discarding message because the queue is full` | 已删除无效的 `ages.clear()` 调用，重新拉起后看到建图。队列满的根因未定，复测时对齐板端扫描时间、TF 与电脑显示时间，分别统计丢帧 |
| 08 | 静止时右后 −109.38° 间歇进入 20 cm 区域。左转后 `pre scan`，最近约 0.331 m，预检断言退出码 1 | 现场确认原扫描边缘有立柱。转后 −106.79° 在原过滤区外，归因未定。复核实物与原始扫描，转弯前重新核验完整旋转范围 |
| 09 | 0.06–0.10 m/s 分段直行，先后出现 `scan guard`、`speed`、`no motion`、`drift`、`sustained speed`、`delay` | 触发条件已定位，速度峰值与循环延迟的根因未定。延长启动窗口后仍会提前停车。分别记录指令间隔、反馈时间和停车后位移，以独立测距复核单次 50 cm |
| 10 | 0.40 rad/s、2.2 s 出现 `stop timeout`，延长到 4 s 后出现 `stop turn guard` | 原短测未覆盖本次 3.44 s 起转延迟。发送零速后仍续转约 36.4°，具体原因未定。复测须同步采集发送、轮速、陀螺仪和停稳时间，先查明续转再验收定角 |

## 只读记录器在 Humble 下退出异常

`CASE6-ISS-20261214-11`，`test-harness`，根因已确认。开发机断网容器 `osrf/ros:humble-desktop`（本地镜像 ID 前缀 `d558d73d8965`），Python 3.10，工作区新增脚本，不涉及开发板、CANN 或模型。按[单次动作复盘](14-r550-debug-workflow.md)在容器内监听合成的 `/test_velocity` 和 `/odom`，发送 SIGINT。首次退出码 1，`rclpy.spin_once` 抛出 `ExternalShutdownException`，最终保存了 JSON 但未输出摘要。补充处理该异常并将监听提示移到标准错误后，重测退出码 0，在线与离线摘要逐字一致。模拟前进 7 cm，零速后变化 2 cm。临时容器已释放，仅保留测量摘要，8T 实车采集待测。

## 周边建图时的控制与地图回读

与 07–10 项使用同一块 8T 板和同一建图会话。2026-12-14 晚复测 10 项时，临时控制进程曾在约 1.47 s 报 `BrokenPipeError`，车身未转。原因未完全定位。模拟串口测试覆盖合并心跳、过期心跳和断联，断联后约 95 ms 观察到首条零速指令。随后实车仍发生大幅续转，10 项保持开放，详见[转动后地图记录](15-r550-calibration-baseline.md#后续实车转动与地图回读)。

`CASE6-ISS-20261214-12`，`contract`，本次地图已修复。板端 Humble 的 `nav2_map_server` 在独立域 68 读回 `map_saver_cli` 保存的三值 PGM 时，节点成功激活，但输出为空闲 25512、占用 2352、未知 0。原始 YAML 的 `free_thresh: 0.25` 将灰度 205 对应的占用概率约 0.196 判为空闲。保留板端原始导出供比对，使用 `r550.yaml` 将阈值设为 0.19，保持图像、原点和占用阈值不变。回读后未知 13167、空闲 12345、占用 2352，逐格比对差异为 0。未更改系统默认配置。后续每次导出都应检查未知格是否保留。

## 左转续转的分段排查

`CASE6-ISS-20261214-10` 仍为 `open`。2026-12-14 在原 8T 建图会话中用伪终端替代底盘，主动停车 3 次和心跳中断 3 次均收到 35 条完整零速帧。没有向真实 ROS 串口写入。另经蓝牙静止回读四次，均为 Kp 300、Ki 300、直行纠偏 50。两版原厂增量 PI 函数的离线回放均表明，编码器反馈保持为零时，目标归零仍可能留下非零控制输出。未同步测量实车串口接收、轮速与电机输出，根因仍为 `hypothesis`。测试明细及后续判据见[停车链路复核](16-r550-stop-response.md)。不能用延长发令、提高上限或重复发送零速代替下位机验证。

## 已登记的限制，不是已观测故障

- 无训练 PTH 时，CPU 分类器使用 ImageNet backbone + 随机 5 类 head，预测可能错误。
- `get_soc_version()` 在找不到 `npu-smi` 时回退到 `Ascend310B4`，不能替代真实目标板探测。
- NPU 初始化失败会自动回退 CPU；必须保留日志和 `use_npu` 状态。
- `setup.sh` 现在强制使用 `ascend` Python 3.9 并设置 `PYTHONNOUSERSITE=1`，不再调用系统 pip 或 base。
- Gradio `--share` 和 `0.0.0.0` 是扩大访问面的配置，不是安全部署。

## 悬空短测的左右轮差异

`CASE6-ISS-20261214-10` 仍为 `open`。2026-12-14，原 8T 建图会话下只执行一次悬空左转。BLE 左右轮显示峰值分别为 0 和 4 cm/s，首帧零速写入后约 0.726 s 进入持续静止区间。两路反馈都基于编码器，尚无独立轮速真值。复现命令、数据摘要和下一步判据见[悬空短测记录](16-r550-stop-response.md#驱动轮悬空时的左右轮反馈)。未调整 PI 或 Flash，未完成落地转角标定。

2026-12-14 [四向复查](18-r550-bench-validation.md)发现本轮四次均为左轮先响应，左转时右轮在首条零速写入后约 0.68 s 才出现明显反馈。向前触发限速，原记录尾段静止时间不足，另采 12 s 才复核到静止。仍为 `open`。不能将上一轮的左右轮差异直接解释为固定一侧故障。

## 记录规则

出现真实失败时按统一模板补 `CASE6-ISS-YYYYMMDD-NN` 条目，至少包含环境、复现命令、原始错误、判定层级、根因状态和回归结果。不能把“CPU 回退可用”写成“NPU 验证通过”。
