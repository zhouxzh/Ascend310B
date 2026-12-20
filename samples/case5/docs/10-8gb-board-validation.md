# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 模型与数据 | `observed-pass`，固定 DFT 的 ONNX 与 8T OM 两文件、`signal-demo` 通过 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，安装前后均为 255 passed、1 skipped、14 warnings，硬件集成项未启用 |
| 仪表盘入口 | `observed-pass`，`bash scripts/run_dashboard.sh --sigrok-bridge build/sigrok_capture_bridge` 在 Qt offscreen 环境存活 10 秒；有 Qt 绘图警告，未连接或确认仪器采集 |
| 正式 NPU 数值验证（首次） | `observed-fail`，`python -m time_frequency_dashboard.model.verify_npu_model` 返回 1，`ModuleNotFoundError: No module named 'aclruntime'` |
| 独立 PyACL 数值诊断 | `observed-pass`，同一 DFT OM 与 ONNX 比较、输入 `[1,2,10000]`、输出 `[1,2,201,1]`、最大绝对误差 0.0002921224，原断言 `rtol=atol=0.002` 通过，ACL 正常释放 |
| 正式 NPU 数值验证（修复后） | `observed-pass`，原入口退出 0，输出 `(1,2,201,1)`、最大绝对误差 0.000292122、归一化最大误差 0.000876455，满足原断言 `rtol=atol=0.002` |
| 仪表盘 NPU 分析线程（修复后） | `observed-pass`，`AnalysisService` 使用正式 `AscendOmRunner` 完成三个合成双通道窗口，均报告 `NPU (Ascend 310B)`，资源正常释放 |
| 实际连续双通道仪器采集 | `untested`，未启用真实仪器集成测试 |

独立 PyACL 诊断验证了 OM 和设备能够实际计算。该诊断首次执行数值通过但测试工具调用了错误的清理方法，返回 1；改用该工具的 `close()` 复测成功，保留两次日志。

## aclruntime 环境修复与复测

对 16 GB 和 24 GB 板端的只读检查证明两板均已安装 `aclruntime 0.0.2`，来源记录均为原始 `aclruntime-0.0.2-cp39-cp39-linux_aarch64.whl`，扩展文件 SHA-256 一致。8 GB 板此前没有该模块。使用 [Ascend 官方原始 wheel](https://aisbench.obs.myhuaweicloud.com/packet/ais_bench_infer/0.0.2/aclruntime-0.0.2-cp39-cp39-linux_aarch64.whl) 完成修复。

| 校验对象 | SHA-256 |
| --- | --- |
| 下载的原始 CPython 3.9 AArch64 wheel | `d012738eacb582b835bb3ece6becf0d713a7888c3aaa75b6a579491aca880130` |
| wheel 内及安装后的 `aclruntime.cpython-39-aarch64-linux-gnu.so`（三板一致） | `4d97ad7da2555520ff165610e4b7b162d8ec0251548664ba9d5cbf99d1520d7d` |

同名 `/ait/` 构建在初次校验时与历史固定文档的 SHA-256 不一致，重新核对当前上游校验文件后发现其已为 `fe5e28e3acf08d457953962cc3a8208a500fdc648c710fbc156c3e83bdd7fa4a`，扩展文件与其他两板不同。因此本轮选择原始发布地址的同哈希扩展，未安装该另一个构建。使用 `python -m pip install --no-index --no-deps` 安装，前后 `pip freeze` 比较仅新增 `aclruntime`；conda 环境、Python ABI、PyACL 和 CANN 版本保持一致。

正式 NPU 验证在安装后执行原命令，ACL 初始化、设备打开、OM 加载、推理、卸载和 finalize 均成功。正式 `AnalysisService` 对三次合成 1 kHz 双通道输入报告的推理边界耗时依次为 1.716787、1.595202、1.491659 ms，输出均为有限值，最大功率为 0.3330078125。该小样本仅为运行与数值证明。完整 pytest 复测为 255 passed、1 skipped，模型和数据复核均通过。

板端 `docs/evidence/8gb-case-validation-20261220T033801Z/` 保留 `summary.json`、首次 `representative-npu.log`、两次独立 PyACL 日志，以及 `aclruntime-install.log`、`aclruntime-import.log`、`official-npu-retry.log`、`analysis-worker-npu-retry.log`、`pytest-aclruntime-retry.log`、前后依赖清单和 `followup-summary.json`。首次正式失败、诊断工具清理失败与本轮修复成功独立保留。
