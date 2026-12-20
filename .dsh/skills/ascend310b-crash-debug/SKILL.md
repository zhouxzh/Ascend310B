---
name: ascend310b-crash-debug
description: 昇腾310B专用。分析退出码、卡死、设备丢失与内存增长。仅适用于 Ascend 310B1/310B4。
---

# 昇腾310B崩溃与卡死排查

本 skill 参考 CANNBot `ascendc-crash-debug` 的稳定性排查路径，但平台范围、探针和停止条件已改为 310B；不替代 CANNBot 原技能。

## 范围

只处理 310B1/310B4。先记录 8T/20T、CANN/驱动、设备节点、进程命令和精确退出码；这些事实决定后续路径。

## 最小证据

```text
命令和 cwd:
target 8T/20T:
CANN / driver:
npu-smi:
设备节点 / 内核模块:
exit code / signal:
stderr / plog:
输入 shape/dtype/模型哈希:
是否可复现:
```

没有原始日志和可复现输入时，不写“硬件坏了”或“算子不支持”。

## 编译负载与开发板意外重启

- 编译 ROS 2、PCL、OpenCV 等大型 C++ 工程之前，先确认目标板 MAC、8T/20T、`uptime`、`/proc/sys/kernel/random/boot_id`、`free -h`、`df -h`、根分区读写状态、温度和运行进程。需要时用 `vmstat 1 5` 查看内存和 I/O 等待，记录 `npu-smi info`。出现 I/O 错误或只读根分区时优先备份工程。
- 对已授权的高负载板端构建，暂停本次任务正在运行且确实占用 CPU、内存或 I/O 的相机、点云、SLAM、推理及无关构建等进程。先记录启动参数和恢复入口，仅停止已识别的任务进程。保留 SSH、网络、系统服务、CANN 驱动及已有 conda 环境。
- 8T 或有编译重启历史的开发板从单任务编译开始，使用 `CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1 colcon build --executor sequential --parallel-workers 1`，按内存、温度和实际稳定性决定是否提高并发。保留增量产物和日志，避免重复全量编译。ROS 2 Humble C++/Python 构建用系统 ROS 环境，NPU 任务使用原有 `ascend`。
- 如果 SSH 与 ping 同时失联，优先核对电源、网络、串口、重连后的启动 ID 和 uptime，区别进程退出、整板重启及单纯 Wi-Fi 丢失。查看 `journalctl -b -1 -k`、当前内核日志、OOM/thermal/watchdog/存储错误和 APEI/LPM 告警。没有上次故障日志时不得把重启直接归因于内存、供电、温度或 CANN。已知 NPU Alarm 不单独作为阻断依据。
- 多次在同一构建阶段出现整板重启，保留源码、配置、报告和部署清单的校验备份，停止反复全量构建。优先在电脑上以匹配的 ARM64 Ubuntu/ROS 版本构建可校验的镜像或二进制，随后在真实目标板做最小运行验证。QEMU 下的 `ldconfig`/libc-bin 崩溃属于仿真构建问题，单独分析，不能归结为板端 CANN 或驱动故障。
- 构建结束后核对原有 CANN、conda 环境，按任务需要恢复已暂停的传感器和服务，验证实际数据。只在用户授权的范围内恢复设备动作。


## 分层排查

### 1. 进程退出 / signal

- 保存完整 stderr、退出码和运行时间。
- 检查是否是可执行文件、Python 解释器、动态库或环境变量问题。
- 用最小可执行输入重跑，不要先跑完整模型。

### 2. 卡死 / 同步

- 检查是否为 stream/event 未同步、队列空转、buffer 未释放或设备等待。
- 记录最后一条成功日志和同步调用。
- 不通过无限延长 timeout 掩盖明确卡住的位置。

### 3. 内存 / 越界

- 核对输入输出字节数、对齐、Buffer 容量和生命周期。
- 检查重复释放、重复使用、未释放和越界写入。
- 对 310B 设备内存以 `npu-smi` 和实际进程状态为依据，不用桌面 GPU 经验猜测。

### 4. 设备异常

- 检查设备节点、驱动模块和 `npu-smi` 是否仍可见。
- 只有用户明确授权时才允许 reset、重启服务或修改设备状态。
- 设备异常与模型业务异常分开报告。

## 常用只读检查

通过 `ascend_board_exec`：

```text
npu-smi 信息
ps / 进程命令
dmesg 中相关设备错误（按权限）
/var/log 下相关 CANN 日志（按权限）
```

通过 `ascend_board_run` 运行最小复现程序，必须显式 `allowStateChange: true`。target 的 `workdir` 固定为 `/home/HwHiAiUser/Ascend310B`。`cwd` 仅限仓库及其子目录或 `/tmp/ascend310b-debug/` 外设诊断目录。进入 `samples/caseN/` 后使用 `python scripts/download_models.py` 和按需使用 `python scripts/download_datasets.py`。模型、数据分别落在当前案例的 `models/`、`data/`，不得回退到 home。详见 `ascend310b-case-testing`。

## 停止条件

- 设备已经从系统消失：停止重跑模型，保留状态并交给用户处理。
- 需要 reset、升级、删除或修改系统文件：停止，要求用户明确操作。
- 没有可复现输入、日志或版本：只能写 `blocked` / `untested`。
- 错误发生在 device 层时，不要继续做数值或性能判断。
