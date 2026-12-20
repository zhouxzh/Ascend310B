---
name: ascend310b-crash-debug
description: 昇腾310B专用。分析退出码、卡死、设备丢失与内存增长。面向 310B1/310B4。
---

# 昇腾310B崩溃与卡死排查

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 核对步骤

按时间对齐 PID、首个失败调用、plog 和内存变化。区分进程崩溃与设备重置，保留现场，不重启、不清日志。

## 编译负载与开发板意外重启

- 编译 ROS 2、PCL、OpenCV 等大型 C++ 工程之前，先确认目标板 MAC、8T/20T、`uptime`、`/proc/sys/kernel/random/boot_id`、`free -h`、`df -h`、根分区读写状态、温度和运行进程。需要时用 `vmstat 1 5` 查看内存和 I/O 等待，记录 `npu-smi info`。出现 I/O 错误或只读根分区时优先备份工程。
- 对已授权的高负载板端构建，暂停本次任务正在运行且确实占用 CPU、内存或 I/O 的相机、点云、SLAM、推理及无关构建等进程。先记录启动参数和恢复入口，仅停止已识别的任务进程。保留 SSH、网络、系统服务、CANN 驱动及已有 conda 环境。
- 8T 或有编译重启历史的开发板从单任务编译开始，使用 `CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1 colcon build --executor sequential --parallel-workers 1`，按内存、温度和实际稳定性决定是否提高并发。保留增量产物和日志，避免重复全量编译。ROS 2 Humble C++/Python 构建用系统 ROS 环境，NPU 任务使用原有 `ascend`。
- 如果 SSH 与 ping 同时失联，优先核对电源、网络、串口、重连后的启动 ID 和 uptime，区别进程退出、整板重启及单纯 Wi-Fi 丢失。查看 `journalctl -b -1 -k`、当前内核日志、OOM/thermal/watchdog/存储错误和 APEI/LPM 告警。没有上次故障日志时不得把重启直接归因于内存、供电、温度或 CANN。已知 NPU Alarm 不单独作为阻断依据。
- 多次在同一构建阶段出现整板重启，保留源码、配置、报告和部署清单的校验备份，停止反复全量构建。优先在电脑上以匹配的 ARM64 Ubuntu/ROS 版本构建可校验的镜像或二进制，随后在真实目标板做最小运行验证。QEMU 下的 `ldconfig`/libc-bin 崩溃属于仿真构建问题，单独分析，不能归结为板端 CANN 或驱动故障。
- 构建结束后核对原有 CANN、conda 环境，按任务需要恢复已暂停的传感器和服务，验证实际数据。只在用户授权的范围内恢复设备动作。


## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
