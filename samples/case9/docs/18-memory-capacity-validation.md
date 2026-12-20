# 聊天模型内存档位与运行边界

同为 Ascend310B4 / 8T 的开发板可能配备 8 GB 或 16 GB 内存。模型的可运行性必须同时记录芯片、物理容量、框架、制品和请求协议。本文汇总三种板卡的实测容量证据，用于选择案例 9 的运行路径。

## 板卡与预检条件

| 物理容量 | 芯片与算力 | 本轮 Linux `MemTotal` | NPU 记账总量 | MindSpore 默认启动前记账空闲门槛 |
| --- | --- | ---: | ---: | ---: |
| 8 GB | Ascend310B4 / 8T | 7,727,148 kB | 7,546 MB | 6,144 MB |
| 16 GB | Ascend310B4 / 8T | 15,984,680 kB | 15,610 MB | 6,144 MB |
| 24 GB | Ascend310B1 / 20T | 24,241,372 kB | 23,673 MB | 8,192 MB |

日期为 2026-12-20，公开源码提交为 `3c676a3394f1ae35d5fd65c00ee267bb48305efc`。两种 B4 容量使用相同的 SoC 策略和不同的实测记录。环境为 CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25、MindSpore 2.4.10、MindNLP 0.4.1，关闭用户 site。两块 B4 板的 `Health: Alarm` 均作为独立硬件诊断记录。

Linux 可用内存、`npu-smi` 的设备总体记账余量及 MindSpore 分配器实际可用内存分别来自不同的统计口径。6,144 MB 和 8,192 MB 是当前软件的启动前保护值，不能当作各模型的独立峰值需求。下文所称最低已验证容量，是现有离散物理档位中完成真实生成的最小档位，仍受输入长度、输出预算、精度、框架和当时可用资源影响。

## 8 GB B4 当日复测

8 GB 板从公开仓库检出 Case 9，原有 Case 6 资产保留。模型采用同一 Hugging Face 固定 revision `b1a498e2af91da8e44aec6e7569d3c5ac743190f`。默认 HF Mirror 返回 HTTP 308 后使用 Hugging Face 原站，21 项 8T 运行资产（4,019,863,174 字节）与课堂数据包分别完成离线校验，未修改原有哈希。

### 默认 MindSpore worker

| 观测点 | NPU 记账已用/总量 | 记账空闲 |
| --- | ---: | ---: |
| 初次空闲探测 | 3,936 / 7,546 MB | 3,610 MB |
| 对本次模型与数据文件完成定向缓存释放后 | 3,068 / 7,546 MB | 4,478 MB |
| 正式 worker 启动前 | 3,076 / 7,546 MB | 4,470 MB |
| worker 的 HBM 预检 | 6,116 / 7,546 MB | 1,430 MB |
| worker 退出后 | 5,241 / 7,546 MB | 2,305 MB |

默认 Qwen1.5-0.5B-Chat 的正式 worker 使用 `127.0.0.1:8090` 及 `configs/release-model.json`，在 `hbm_accounted_headroom_insufficient` 处以退出码 1 停止，未进入权重加载和 API 生成。NPU 记账空闲为 1,430 MB，低于 6,144 MB 既定值。状态为 `observed-fail`（启动前内存门）。本轮未降低保护门槛或切换设备。其余七种 MindSpore 候选共用该门槛，本轮未在 8 GB 板逐一加载；它们的模型级生成表现保持 `untested`，不能将这次通用资源门失败冒充七次独立分配失败。

原始证据位于板端 `samples/case9/docs/evidence/8gb-memory-20261220/mindspore-20261220T025712Z/`，其中 `summary.json`、`worker.log`、`samples.json` 保存结果、异常及采样记录。早期端口配置错误（15009 被固定 8090 契约拒绝）的日志另存，未作为内存实验结果。

### PyACL 静态 KV 路径

历史公开 B4 发布记录在 NPU 总量 7,546 MB 的 8 GB 板上完成了 Qwen2.5-0.5B-Instruct 静态 KV 的 OM 加载、JSON/SSE、短生成和浏览器服务验收，见 [静态 KV 发布](10-8t-static-kv-release.md) 及 [验证与限制](04-validation-and-limitations.md)。本次从固定 HF revision 获得额外的 ONNX 原图，按公开 B4 锁校验九个制品及派生运行时锁；复用案例模型目录中的已验证文件。

| 观测点 | NPU 记账已用/总量 |
| --- | ---: |
| MindSpore 失败退出后的基线 | 5,243 / 7,546 MB |
| PyACL 锁定制品校验并释放对应文件缓存后 | 3,827 / 7,546 MB |
| PyACL worker 就绪 | 5,853 / 7,546 MB |
| 生成期间最高采样值 | 5,910 / 7,546 MB |
| 从启动到生成结束的最高采样值 | 6,253 / 7,546 MB |
| worker 退出后 | 4,120 / 7,546 MB |

静态 KV worker 在 50.93 秒后就绪，固定中文城市问答使用 39 个输入词元、最多 4 个输出词元，返回 HTTP 200、实际完成 2 个词元、`finish_reason=stop`，回答为“北京”。本轮为 `observed-pass`（B4 OM 真实短生成）；6,253 MB 是时点采样最大值，不能视为连续峰值或精确的最低物理容量。板端原始证据位于 `docs/evidence/8gb-memory-20261220/acl-20261220T025841Z/`。

完整独立服务 `scripts/run/run-static-kv-standalone.sh` 在同一块 8 GB 板上也通过。网页 HTTP 200、网关健康正常；同一短问经网关生成 2 个词元，回答为“北京”，完成原因 `stop`。启动用时 67.83 秒，NPU 记账采样最高 6,207 / 7,546 MB，生成期间最高 5,919 MB，服务停止后回到 4,037 MB，三个服务端口均关闭。该次完整入口记录为 `observed-pass`，证据位于 `docs/evidence/8gb-memory-20261220/full-acl-20261220T030343Z/`。两次互相独立的采样峰值存在差异，不能将任一值解释为精确最低内存。

## 16 GB、24 GB 的独立证据

16 GB B4 的历史逐模型实测见 [16GB MindSpore 验证](16-8t-16gb-mindspore-validation.md) 和 [16GB 模型矩阵](17-8t-16gb-model-validation-matrix.md)。默认 Qwen1.5-0.5B 在历史清洁资源环境中完成 256 token 生成；一次 8 token JSON/SSE 的 NPU 记账从加载前 3,727 MB 上升到加载后 12,703 MB，停止前 14,144 MB。256 token 批次记录至 14,603 / 15,610 MB。2026-12-20 目录迁移复测在另一轮 NPU 作业结束后仍只有 4,211 MB 记账空闲，低于 6,144 MB，退出码 1。该次失败属于资源状态，不能覆盖此前 16 GB 成功记录。原始复测证据为 `docs/evidence/layout-entry-retry-20261220T022338Z/`。

2026-12-20 本轮 16 GB B4 对照在 Case 6 作业结束且 NPU 空闲后，重新校验默认模型并对案例 9 的已验证模型和数据文件定向释放缓存，保持与 8 GB 相同的 6,144 MB 启动保护值。Qwen1.5-0.5B worker 在 60.34 秒后就绪，同一中文城市问题输入 29 个词元（不同分词器）、最多生成 8 个词元，实际输出 2 个词元“北京”并以 `stop` 完成，HTTP 200。

| 观测点 | NPU 记账已用/总量 | 记账空闲 |
| --- | ---: | ---: |
| Case 6 退出后基线 | 10,673 / 15,610 MB | 4,937 MB |
| 对案例 9 已校验文件定向释放缓存后 | 7,071 / 15,610 MB | 8,539 MB |
| MindSpore worker HBM 预检 | 9,065 / 15,610 MB | 6,545 MB |
| worker 就绪 | 14,931 / 15,610 MB | 679 MB |
| 生成期间最高采样值 | 14,960 / 15,610 MB | 650 MB |
| worker 退出后 | 5,207 / 15,610 MB | 10,403 MB |

本轮 16 GB B4 为 `observed-pass`，最高采样记账 14,960 MB。原始证据位于板端 `docs/evidence/16gb-memory-20261220/mindspore-20261220T030434Z/`，其中 `health.json` 含预检明细，`response.json` 含实际生成词元。前述两次失败记录仍保留。两种容量的默认模型使用同一提交、同一锁定权重、同一上下文配置与相同启动门；8 GB 在加载前退出，16 GB 在定向释放案例文件缓存后完成生成。其余七款模型使用已归档的逐模型 16 GB/24 GB 实测，未在本轮重复全部生成实验。

24 GB B1 使用独立 20T 证据。同期首次完整服务启动在 90 秒冒烟时限内未就绪（`observed-fail`），证据为 `docs/evidence/layout-entry-20261220T020138Z/summary.json`。延长复测等待时间后，默认 MindSpore worker 约 99.1 秒就绪（`observed-pass`），配置与网页 HTTP 200，健康状态 `healthy=true`、`ready=true`。首次失败属于启动等待超时，未证实为内存不足。复测原始证据为 `docs/evidence/layout-entry-retry-20261220T021525Z/`，历史各模型真实生成证据见 [验证与限制](04-validation-and-limitations.md)。

## 模型最低已验证物理容量

2026-12-20 统一环境复测使用 CANN 8.0.0、driver 25.2.0 和 Python 3.9.25，代码提交 `80d52ec0b72ef92f22ec47283732fe1ba2ed7967`。三个档位均实际返回 HTTP 200 和两个完成词元。8 GB B4 的静态 KV 启动用时 67.91 秒，24 GB B1 的默认 MindSpore 启动用时 60.70 秒，16 GB B4 新环境的默认 MindSpore 启动用时 60.42 秒。16 GB 前两次 MindSpore 启动的记账空闲分别为 2,498 MB、5,680 MB，低于 6,144 MB 保护值，第三次在定向释放已完成案例的普通文件缓存后通过。原始日志分别保留在板端 `docs/evidence/unified-env-chat-8gb-20261220T073239Z/`、`unified-env-chat-24gb-20261220T073853Z/`、`unified-env-chat-16gb-20261220T074359Z/`、`unified-env-chat-16gb-20261220T074544Z/` 和 `unified-env-chat-16gb-20261220T074644Z/`。容量结论维持下表的实测档位。

下表中的权重文件体积来自固定模型清单（GiB，包含同 profile 的分词器及配置）；物理容量结论依据已测过的实际生成。所有 MindSpore 模型在 8 GB 当前启动门不满足时均不应发起独立加载；对其他七个模型保留未测试状态。

| 模型与后端 | 权重包约 GiB | 8 GB B4 当前 | 16 GB B4 实测生成 | 24 GB B1 历史生成 | 最低已验证成功容量 |
| --- | ---: | --- | --- | --- | --- |
| Qwen1.5-0.5B-Chat / MindSpore | 1.17 | 启动前 HBM 门失败 | 本轮短答通过；历史 JSON/SSE，256 token | JSON/SSE、短请求稳定性 | 16 GB（空闲余量足够） |
| Qwen1.5-1.8B-Chat / MindSpore | 3.43 | 共有门槛阻塞，未加载 | 首次 8 token 分配失败 | 8 token 问答 | 24 GB（短生成） |
| Qwen2-0.5B-Instruct / MindSpore | 0.93 | 共有门槛阻塞，未加载 | 8/64 token | 短请求、46 token | 16 GB |
| Qwen2-1.5B-Instruct / MindSpore | 2.88 | 共有门槛阻塞，未加载 | 8/32 token | 64/128/192 token | 16 GB（短生成） |
| Qwen2.5-0.5B-Instruct / MindSpore | 0.93 | 共有门槛阻塞，未加载 | 256 token 请求 | JSON/SSE | 16 GB |
| Qwen2.5-1.5B-Instruct / MindSpore | 2.89 | 共有门槛阻塞，未加载 | 中文至 96、英文 128 token 文本完整 | 低占用时生成通过 | 16 GB（受测预算） |
| TinyLlama-1.1B-Chat / MindSpore | 2.05 | 共有门槛阻塞，未加载 | 英文 8/32/64 token | 短请求 | 16 GB（英文短生成） |
| DeepSeek-R1-Distill-Qwen-1.5B / MindSpore | 3.32 | 共有门槛阻塞，未加载 | 加载退出，未生成 | 曾生成，后续同板也发生 OOM | 24 GB（仅有条件成功，稳定下限未知） |
| Qwen2.5-0.5B-Instruct / PyACL 静态 KV | 1.18 注 | 本轮 worker 与完整服务均完成 2 token | 独立静态 KV 长生成记录 | 独立 B1 专用 OM | 8 GB（B4 专用短生成） |

注：静态 KV 一行体积为 B4 OM 文件大小，其他为 MindSpore 检查点及分词器包。文件大小与运行内存分配量是不同指标。TinyLlama 历史 OM 的验证归档涉及独立环境，当前共享聊天目录中的 TinyLlama 模型结论只对应 MindSpore profile。

若需要精确到具体 MB 的每模型最低物理内存，需要在相同 runtime、同权重、同输入/输出预算下逐步使用不同物理容量并重复生成实验。目前保留可证明的最小成功档位，未测试过的中间容量以及未成功配置的最小值保持未知。

## 新增 8 GB 板与 20T 板复验

2026-12-20 使用公开提交 `93f6ac160ad69cbdf0be38a9d188fec2e71c4b80` 在独立 8 GB B4（测试板 B）及 24 GB B1（测试板 C）进行实际对话复测。两板使用统一 `ascend` 环境，固定模型资产通过清单校验。

| 开发板与后端 | 结果 | NPU 记账内存观测 | 实际生成 |
| --- | --- | --- | --- |
| 测试板 B，8 GB B4，Qwen1.5-0.5B MindSpore | `observed-fail`，启动前 HBM 保护 | 预检空闲 2,585 MB，要求 6,144 MB | 未加载权重、未生成 |
| 测试板 B，8 GB B4，Qwen2.5-0.5B PyACL 静态 KV 完整服务 | `observed-pass` | 最高采样 6,969 / 7,546 MB，生成结束采样 5,923 MB | 67.73 秒就绪，网页及网关通过，HTTP 200，2 token「北京」 |
| 测试板 C，24 GB B1，Qwen1.5-0.5B MindSpore | `observed-pass` | 最高采样 18,839 / 23,673 MB，生成结束空闲 4,834 MB | 60.60 秒就绪，HTTP 200，2 token「北京」 |

8 GB 板的默认 MindSpore 实测失败与静态 KV 成功均保留，后者的采样最高值包含启动期设备记账，生成结束用量另列。24 GB 实测的进程关闭后日志出现 multiprocessing EOF 与连接拒绝异常，实际短生成结果已完成。其余七款 MindSpore 候选在新增 8 GB 板尚未独立加载。116 板按用户要求暂停验收，121 板处于其他模型评估任务中，两者本轮未测试。

原始记录分别位于 测试板 B `docs/evidence/unified-env-chat-8gb-114-20261220T092545Z/`、`docs/evidence/unified-env-chat-8gb-114-20261220T092639Z/`，测试板 C `docs/evidence/unified-env-chat-24gb-20261220T092137Z/`。本轮观察与已有最低成功物理容量档位一致。

## 正式版本同步后的 8 GB 复查

2026-12-20 使用公开提交 `6a48209655018a76b89de24d0cfb4577a1878465`。测试板 A 在模型校验时出现 I/O 错误和 `Errno 30: Read-only file system`，软件测试、CLI 与 NPU 查询均以信号 7（SIGBUS）终止，SSH 随后在密钥交换阶段重置。数据校验通过，模型校验退出 1；本轮完整聊天服务 `untested`，存储故障根因待查。该轮原始证据目录为 `docs/evidence/unified-env-retest-8gb-112-postsync-20261220T124326Z/`，因存储故障未能写入汇总文件。

测试板 B 独立复查使用相同 8 GB / 8T 档位，数据、21 个模型文件、目录契约和 CLI 校验通过，206 项软件测试通过、3 条警告。

| 模型与后端 | 实测状态 | 内存与生成记录 |
| --- | --- | --- |
| Qwen1.5-0.5B Chat / MindSpore | `observed-fail` | 启动退出 1，预检空闲 2,419 MB，保护要求 6,144 MB，未生成 |
| Qwen2.5-0.5B Instruct / PyACL 静态 KV | `observed-pass` | 67.64 秒就绪，网页、网关、问答 HTTP 200；输入 39、生成 2 个词元「北京」，最高记账采样 6,966 / 7,546 MB |

原始证据分别位于 测试板 B `docs/evidence/unified-env-chat-8gb-114-postsync-20261220T125127Z/`（MindSpore）和 `unified-env-chat-8gb-114-postsync-20261220T125229Z/`（PyACL，包含软件测试日志）。此前模型级最低已验证容量结论保持有效；测试板 A 本轮存储故障与测试板 B 实测分别记录。
