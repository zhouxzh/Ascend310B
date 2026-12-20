# 三板案例 1–9 统一环境检查

2026-12-20 对三块板的现有 `ascend` 环境执行逐项检查。三板均为 CANN 8.0.0、driver 25.2.0、Python 3.9.25、ABI `cpython-39-aarch64-linux-gnu`，`PYTHONNOUSERSITE=1`；PyACL 和 41 个直接依赖均在独立 Python 进程中实际导入成功。以下版本为 `importlib.metadata.version()` 查询值；存在多份分发元数据时，版本查询不等同于实际模块二进制版本。

统一安装入口与基线位于 [`dependencies/README.md`](../../dependencies/README.md)。历史兼容锁及各案例本地、离线导出和历史部署依赖仍保留。板端使用统一的 `opencv-python-headless` 分发包，通过 `cv2` 导入；禁止同时安装多个 OpenCV 分发包来满足不同历史声明。

## 迁移前直接依赖逐项版本

| 分发包 | 使用案例 | 8 GB B4 | 16 GB B4 | 24 GB B1 |
| --- | --- | --- | --- | --- |
| aclruntime | 5 | 0.0.2 | 0.0.2 | 0.0.2 |
| aiohttp | 8 | 3.10.10 | 3.10.10 | 3.10.10 |
| aiortc | 8 | 1.9.0 | 1.5.0 | 1.9.0 |
| ais-bench | 3 | 0.0.2 | 0.0.2 | 0.0.2 |
| av | 8 | 12.3.0 | 10.0.0 | 12.3.0 |
| cryptography | 4 | 42.0.8 | 38.0.4 | 42.0.8 |
| faiss-cpu | 7 | 1.7.4 | 1.7.4 | 1.7.4 |
| fastapi | 1,2,3,4,7,9 | 0.115.2 | 0.115.12 | 0.115.2 |
| gradio | 6 | 4.44.0 | 4.44.0 | 4.44.0 |
| httpx | 1,4,9 | 0.28.1 | 0.28.1 | 0.28.1 |
| huggingface-hub | 9 | 0.36.2 | 0.25.2 | 0.36.2 |
| mido | 3 | 1.3.3 | 1.3.3 | 1.3.3 |
| mindnlp | 9 | 0.4.1 | 0.4.1 | 0.4.1 |
| mindspore | 9 | 2.4.10 | 2.4.10 | 2.4.10 |
| numpy | 1–9 | 1.26.4 | 1.22.4 | 1.26.4 |
| onnx | 1,3,5,6 | 1.19.1 | 1.16.2 | 1.19.1 |
| onnxruntime | 2,5 | 1.19.2 | 1.15.1 | 1.19.2 |
| opencv-python-headless | 1,2,4,6,7,8 | 4.10.0.84 | 4.10.0.84 | 4.10.0.84 |
| pandas | 4 | 2.0.3 | 2.0.3 | 2.0.3 |
| Pillow | 6,7 | 10.4.0 | 10.2.0 | 10.4.0 |
| pydantic | 3,9 | 2.5.3 | 2.5.3 | 2.5.3 |
| pyqtgraph | 5 | 0.13.7 | 0.13.7 | 0.13.7 |
| PySide6 | 5 | 6.5.3 | 6.8.0.2 | 6.5.3 |
| pytest | 1,3,4,5,6 | 7.2.0 | 7.2.0 | 7.2.0 |
| python-dotenv | 9 | 1.0.1 | 1.0.1 | 1.0.1 |
| python-multipart | 1,4,7 | 0.0.20 | 0.0.20 | 0.0.20 |
| python-periphery | 7 | 2.4.1 | 2.4.1 | 2.4.1 |
| python-rtmidi | 3 | 1.5.8 | 1.5.8 | 1.5.8 |
| pyusb | 5 | 1.2.1 | 1.2.1 | 1.2.1 |
| requests | 1 | 2.32.5 | 2.32.3 | 2.32.5 |
| safetensors | 9 | 0.7.0 | 0.4.5 | 0.7.0 |
| scipy | 2,3 | 1.13.1 | 1.12.0 | 1.13.1 |
| sherpa-onnx | 9 | 1.13.6 | 1.13.6 | 1.13.6 |
| sherpa-onnx-core | 9 | 1.13.6 | 1.13.6 | 1.13.6 |
| sounddevice | 3 | 0.5.3 | 0.5.5 | 0.5.3 |
| tokenizers | 7,9 | 0.19.1 | 0.19.1 | 0.19.1 |
| tomli | 4 | 2.5.0 | 2.0.1 | 2.5.0 |
| torch | 6 | 2.1.0 | 2.1.0 | 2.1.0 |
| torchvision | 6 | 0.16.0 | 0.16.0 | 0.16.0 |
| uvicorn | 1,2,3,4,7,9 | 0.32.0 | 0.34.3 | 0.32.0 |
| websockets | 3 | 12.0 | 12.0 | 12.0 |

## 系统依赖和修复记录

| 系统包 | 案例 | 8 GB B4 | 16 GB B4 | 24 GB B1 |
| --- | --- | --- | --- | --- |
| libportaudio2 | 3 | 19.6.0-1.1 | 19.6.0-1.1 | 19.6.0-1.1 |
| v4l-utils | 1,2,4,6,8 | 1.22.1-2build1 | 1.22.1-2build1 | 1.22.1-2build1 |
| alsa-utils | 3,9 | 1.2.6-1ubuntu1 | 1.2.6-1ubuntu1 | 1.2.6-1ubuntu1 |
| pulseaudio-utils | 3,9 | 1:15.99.1+dfsg1-1ubuntu2.1 | 1:15.99.1+dfsg1-1ubuntu2.2 | 1:15.99.1+dfsg1-1ubuntu2.1 |
| libsigrok-dev | 5 | 0.5.2-3build1 | 0.5.2-3build1 | 0.5.2-3build1 |
| gcc | 5 | 4:11.2.0-1ubuntu1 | 4:11.2.0-1ubuntu1 | 4:11.2.0-1ubuntu1 |
| pkg-config | 5 | 0.29.2-1ubuntu3 | 0.29.2-1ubuntu3 | 0.29.2-1ubuntu3 |
| libfftw3-single3 | 5 | 3.3.8-2ubuntu8 | 3.3.8-2ubuntu8 | 3.3.8-2ubuntu8 |
| rtl-sdr | 5 | 0.6.0-4 | 2.0.2 | 0.6.0-4 |
| sigrok-cli | 5 | 0.7.2-1 | 0.7.2-1 | 0.7.2-1 |
| espeak-ng | 9 | 1.50+dfsg-10ubuntu0.1 | 1.50+dfsg-10ubuntu0.1 | 1.50+dfsg-10ubuntu0.1 |

补齐 8 GB、24 GB 板缺少的 `ais-bench`，16 GB 板缺少的 `python-dotenv`、`sherpa-onnx`、`sherpa-onnx-core`。8 GB 板补装 PortAudio 后 `sounddevice` 从导入失败转为成功；三板分别补齐缺失的语音、SDR 和 sigrok 运行工具。8 GB 板的 libsigrok-dev 首次安装因旧 apt 索引下载返回 404，刷新索引、模拟并经批准安装后成功，编译实际采集桥成功，Case5 正式 DFT NPU 数值复测通过。24 GB 板在 Case6 作业运行期间不安装需要同时升级系统库的 libsigrok-dev。

## 依赖完整性边界

- 8 GB B4 的 41 个直接依赖与统一基线版本一致，全部导入通过，系统必需依赖全部存在。`pip check` 的 CANN `op-compile-tool` 三条诊断将标准库 `getopt`、`inspect`、`multiprocessing` 当作分发包；实际模块存在，审计脚本保留原诊断并单独标记。这一板的统一检查退出 0。
- 16 GB B4 的 41 个依赖全部导入通过，16 个直接包版本偏离基线。发现 14 个分发包存在多版本元数据（如 requests、urllib3、protobuf、cryptography、pyOpenSSL、mindspore-lite）。例如 cryptography 的分发版本查询为 38.0.4，实际导入模块报告 49.0.0。`pip check` 报告八条真实依赖冲突，涉及旧的 aiortc、datasets、gradio、ONNX 及额外的 mediapipe、onnxconverter-common。Case6 作业处于运行中，已安装版本的迁移需在作业结束后独立复核。
- 24 GB B1 的 41 个直接依赖查询版本与基线一致，全部导入通过。发现 wheel、pyOpenSSL、cryptography、certifi 多份分发元数据；需保留独立检查，新环境迁移在活动作业结束后进行。`pip check` 已无扣除标准库误报后的真实依赖冲突。

三板初次逐项核对位于各板 `tmp/environment-audit/audit-final.json`，控制端的副本位于仓库根 `tmp/environment-audit/`。以上为迁移前的记录。

## 统一环境复验

16 GB B4 的 Case6 转换结束后，在独立候选环境中使用 Python 3.9.25 安装统一依赖并通过检查，再将旧环境目录保留为 `ascend-legacy-20261220`，候选环境切换为 `ascend`。安装过程发现 CANN 编译工具还需要四个共享 Python 分发包，三板实际导入与版本核对均通过。

| 共享依赖 | 三板一致版本 |
| --- | --- |
| decorator | 5.3.1 |
| absl-py | 2.3.1 |
| cloudpickle | 3.1.2 |
| tornado | 6.5.10 |

最终直接依赖基线包含 45 个分发包。8 GB 的原 41 项严格审计和新增四项核对均通过；16 GB 与 24 GB 的 45 项严格审计退出 0。24 GB 板将四个过期的分发元数据目录归档，保留实际导入的模块，补齐 libsigrok-dev 后通过采集桥编译与 Case5 NPU 复测。其独立 Case6 作业曾因板端重启中断，原日志没有正常结束标记。三板 11 项系统依赖均已具备，系统包仍使用各板的 Ubuntu 兼容版本。16 GB 新装环境实测解析出的 94 个传递依赖已写入统一约束文件。

## 九案例复测记录

测试源提交为 `80d52ec0b72ef92f22ec47283732fe1ba2ed7967`，使用三板原有模型及数据资产，实际测试环境均为 `ascend`。表中数字为 Python 测试通过数量，各案例的代表性 NPU 推理另行验证。

| 案例 | 8 GB B4 | 16 GB B4 | 24 GB B1 |
| --- | ---: | ---: | ---: |
| 1 | 14 | 14 | 14 |
| 2 | 8 | 8 | 8 |
| 3 | 262 | 262 | 262 |
| 4 | 272 | 272 | 272 |
| 5 | 255，跳过 1 | 255，跳过 1 | 255，跳过 1 |
| 6 | 93 | 93 | 93 |
| 7 | 254 | 254 | 254 |
| 8 | 18 | 18 | 18 |
| 9 | 206 | 206 | 206 |
| 合计 | 1382，跳过 1 | 1382，跳过 1 | 1382，跳过 1 |

Case9 在 16 GB、24 GB 板首次分别出现 205 项通过、1 项失败，原因是板端已有 `.env` 绑定 `0.0.0.0`，与测试默认回环地址的假设冲突。使用明确不存在的测试配置文件后，两板均通过 206 项，测试代码相应隔离配置。24 GB 的 Case8 测试退出 0，但记录到 aioice 事件循环关闭后的异步异常，保留原始警告。

Case1–8 均完成代表性 NPU 复测。Case9 使用 B4 静态 KV 在 8 GB 板完成真实短生成，16 GB B4 与 24 GB B1 使用默认 MindSpore Qwen1.5-0.5B 完成真实短生成。16 GB 的两次启动预检因 HBM 记账空闲分别为 2,498 MB、5,680 MB，低于 6,144 MB 保护值而退出；对已结束案例的普通文件缓存定向释放后第三次通过。具体容量证据见 [案例 9 内存容量验证](../../samples/case9/docs/18-memory-capacity-validation.md)。这些验证覆盖软件入口和代表性推理，真实外设、全模型精度及长时间压力验收仍按各案例独立证据判断。

| 板档位 | 各案例 `docs/evidence/` 下的复测目录 |
| --- | --- |
| 8 GB B4 | `unified-env-retest-8gb-20261220T072705Z/` |
| 16 GB B4 | `unified-env-retest-16gb-20261220T073911Z/` |
| 24 GB B1 | `unified-env-retest-24gb-20261220T073401Z/` |

16 GB 的候选与正式环境审计、旧环境快照位于该板 `tmp/environment-audit/migration-20261220/`。24 GB 的最终审计位于 `tmp/environment-audit/audit-final-45.json`。旧环境与旧元数据归档均保留，未执行清理。

同日后续 Case5 将正式 NPU 接口统一为 PyACL，三板独立调试复测的 DFT 输出与旧版逐元素相同，软件测试各为 257 项通过、1 项跳过，DFT P50/P95 均下降。旧版环境审计维持原记录；统一依赖清单中的 `aclruntime` 当前供 Case3 的 AIS Bench 对照工具使用。详见[Case5 三板迁移复测](../../samples/case5/docs/11-pyacl-migration-validation.md)。
