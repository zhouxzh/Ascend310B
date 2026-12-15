# Case 5 脚本索引

完整安装与实验顺序见 [Case5 操作说明](../README.md)。可授权 Agent 安装依赖。采集和运行脚本使用普通用户权限，udev 规则由管理员配置。

## 日常运行

| 脚本 | 作用 | 前置条件 |
| --- | --- | --- |
| `check_usb_device.sh` | 运行只读 PyUSB 诊断 | 板端 `ascend` 环境 |
| `native_env.sh` | 通过 `source scripts/native_env.sh` 启用案例内开发库 | 已解包到 `outputs/native-deps-jammy/deps/usr`，未解包时沿用系统库 |
| `build_sigrok_capture_bridge.sh` | 用 libsigrok 编译 Hantek `BridgeFrameV1` C 桥 | `gcc`、`pkg-config`、`libsigrok-dev` |
| `run_dashboard.sh` | 加载 CANN、激活 `ascend`、启动 Qt 仪表盘 | 需要的 OM、PySide6 和桥已就绪 |
| `start_dashboard.py` | 从项目根目录调用 Python 仪表盘入口 | 通常由 `run_dashboard.sh` 间接调用 |
| `run_rtl_sdr_npu_demo.sh` | 运行旧的固定 IQ DFT OM 教学 Demo | RTL-SDR DFT OM 已生成 |
| `run_rtl_sdr_npu_inference.sh` | 运行 accepted manifest 的实时 RTL-SDR NPU 服务 | `rtl-sdr`、FFTW、accepted OM/manifest |

运行脚本会加载 CANN 并激活 `ascend`。如果 PulseView、`sigrok-cli`、GQRX、GNU Radio、SDR++ 或 `rtl_test` 正在占用设备，请先关闭对应程序。

## 评估与诊断

| 脚本 | 作用 | 说明 |
| --- | --- | --- |
| `measure_sigrok_streaming.sh` | 编译/运行 Hantek libsigrok 回调吞吐计数 | 不启动 Qt、不做 NPU 推理，也不证明 ADC 无间隙 |
| `benchmark_spectrum_efficiency.py` | 比较 Hantek 频谱计算路径 | 仅性能对照，不替代 OM 验收 |
| `run_volk_npu_benchmark.sh` | 准备并测量 VOLK/ORT/OM 对照 | 板端高级模型评估，见 [07](../docs/07_ascend310b_heterogeneous_signal_processing.md) |
| `benchmark_fftw.c`、`benchmark_rtl_iq_fftw.c` | FFTW C 基准源码 | 需要 `libfftw3-dev` |
| `benchmark_volk_kernels.c` | VOLK C 基准源码 | 仅基准用途 |

`udev/60-case5-hantek6022.rules` 是供管理员安装的 Hantek 用户权限规则。若诊断显示 `writable=False`，按根 README 的权限说明安装后物理拔插设备；不要用 sudo 启动仪表盘绕过问题。

## 输出位置

- Hantek 会话：`data/hantek_sessions/`
- RTL-SDR 实时检测：`data/rtl_sdr_npu_inference/`
- RTL-SDR 固定 DFT Demo：`data/rtl_iq_npu_demo/`
- Hantek 吞吐记录：`data/sigrok_throughput/`

在 `~/Ascend310B/samples/case5` 中运行脚本，保留仓库目录结构。
