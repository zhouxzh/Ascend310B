# 8T 与 20T 开发板扩展验收

2026-12-20 从 GitHub 公开提交 `93f6ac160ad69cbdf0be38a9d188fec2e71c4b80` 复现案例 1 至案例 9。最终本轮执行板为 测试板 B（Ascend310B4 / 8T、8 GB）与 测试板 C（Ascend310B1 / 20T、24 GB）。五块纳入教材对照的板卡包含此前独立实测的 测试板 A、测试板 D、测试板 C，以及新发现的 测试板 B、测试板 E。测试板 E 属于智能小车使用场景，用户要求暂停该板后续验收；另外发现的 测试板 F 为 24 GB / 20T，正在执行独立 SUNRGBD 任务，系统盘仅余约 9 GB，本轮保持未测试状态。

## 新板环境及目录迁移

| 板卡 | 环境与源码 | 目录和资产 |
| --- | --- | --- |
| 测试板 B | Python 3.9.25、CANN 8.0.0、driver 25.2.0；全新候选环境与正式 `ascend` 均通过 45 项直接依赖及 11 项系统依赖审计，真实 `pip check` 冲突为 0，重复分发元数据为 0 | 正式 GitHub 检出至 `~/Ascend310B`，留存 4 个同路径旧源码文件；Case6 历史融合结果迁入 `docs/evidence/`；九案例模型及数据离线校验通过 |
| 测试板 E | 旧 `ascend` 原封保留；源码已同步，独立候选环境安装中断后保留；按用户要求暂停，未切换环境及进行案例运行 | 留存 49 个同路径旧源码文件；旧 Case6 `reports/8T`、`reports/ros_model` 迁入 `docs/evidence/`；已停止本轮创建的下载进程，部分资产未完成校验 |
| 测试板 C | 正式 `ascend` 再次通过统一环境检查；源码为同一公开提交 | 复用已有的固定版本校验资产，九案例目录、模型与数据校验通过 |

测试板 B 原环境缺 21 项直接依赖、4 项版本偏离基线；旧环境保留于 `~/.conda/envs/ascend-legacy-20261220`，旧环境清单、候选和正式审计、旧文件迁移索引保留于 `tmp/new-board-acceptance/`。首次 `conda rename` 因该板 Conda 版本不接受 `-y` 失败并恢复旧环境，修正调用后切换成功。系统库首次安装因镜像的旧索引返回 404，刷新索引再模拟，15 项升级、38 项新增、0 项删除的安装完成，最终 11 项系统依赖通过检查。模型下载时 Case2 的直连网络未取得进展，经过测试后使用 GitHub 同一代理访问原 Hugging Face 固定 revision，已经校验九案例数据和模型；Case4 另行获取固定 revision 的五个 checkpoint 和五个 ONNX 文件，逐项校验。

测试板 E 的旧目录备份位于板端 `tmp/new-board-acceptance/legacy-files-20261220T091201Z/`，迁移索引为同目录的 `moved.json`，旧报告迁移记录在 `layout-migration.json`。在 ROS2 服务退出后完成源码同步与必要系统库安装，随后用户暂停，候选环境保留于 `~/.conda/envs/ascend-next-20261220`，原 `ascend` 未切换。没有执行 Case6 运行入口、真实相机、底盘驱动或运动控制测试。

## 复测协议

各案例依次执行目录契约、模型和数据校验、Python 测试、实际运行入口，以及合成输入的代表性 NPU 验证。Case5 使用 PyACL 固定 DFT，Case6 只启动感知 Web 入口和 ResNet18 ACL 场景分类，Case9 另用实际问答请求验证后端。原始日志按板卡及案例保留于各自 `docs/evidence/`，真实外设、运动控制和完整任务精度仍按各案例的独立验收判断。

测试板 B 的 Case1 与 Case3 第一次入口测试均返回 HTTP 503，原因是新 Git 检出缺少生成的前端 `dist`；同批 Python 测试和真实 NPU 验证已经通过。控制端对与公开提交一致的 Case1、Case3、Case4 前端源码运行 `npm ci`、`npm test` 与 `npm run build`，将构建产物同步至板端并对 20 个文件逐项校验 SHA-256，保留初次失败证据。

测试板 C 的统一环境审计与全部案例软件测试完成，Case5 为 257 通过、1 跳过；其余案例采用各自原测试数量。Case9 默认 Qwen1.5-0.5B MindSpore 真实生成 HTTP 200，29 个输入词元及 2 个完成词元，回答「北京」，启动 60.6 秒。关闭 worker 后原始日志中有 multiprocessing 连接拒绝和 EOF 错误，实际生成与软件测试已通过。该次 20T 各案例原始证据目录为 `docs/evidence/unified-env-retest-24gb-85-20261220T091659Z/`，实际聊天证据位于 Case9 的 `docs/evidence/unified-env-chat-24gb-20261220T092137Z/`。

## 8T 与 20T 九案例实测对照

| 案例 | 测试板 B：8 GB / 8T | 测试板 C：24 GB / 20T | 两板代表性 NPU 路径 |
| --- | ---: | ---: | --- |
| 1 智能考勤机 | 14 通过 | 14 通过 | 人脸检测、512 维特征 |
| 2 目标跟踪检测 | 8 通过 | 8 通过 | SSD 检测与跟踪 |
| 3 智能电子琴 | 262 通过 | 262 通过 | DDSP 两步推理 |
| 4 掌纹识别 | 272 通过 | 272 通过 | CompNet 合成输入 |
| 5 智能数据采集分析仪 | 257 通过、1 跳过 | 257 通过、1 跳过 | PyACL DFT 数值验证 |
| 6 智能小车 | 93 通过 | 93 通过 | ResNet18 场景分类 |
| 7 智能相册 | 254 通过 | 254 通过 | ResNet50 图像向量 |
| 8 实时手势识别 | 18 通过 | 18 通过 | YOLOv10n 手势推理 |
| 9 智能聊天机器人 | 206 通过 | 206 通过 | 8T PyACL 静态 KV 完整服务及 20T MindSpore 短生成 |
| 合计 | 1,384 通过、1 跳过 | 1,384 通过、1 跳过 | 两板九案例实际 NPU 验证通过 |

两板九案例目录、模型、数据和最终运行入口均通过。测试板 B 的 Case1、Case3 在前端产物部署后完整复测，两者 Web 根页和健康接口均返回 HTTP 200，软件测试与真实 NPU 推理再次通过。Case8 的 9 条 Python 警告保留，未影响实测。Case5 唯一跳过项为没有接入真实仪器的集成测试。测试板 B 各案例初测目录前缀为 `docs/evidence/unified-env-retest-8gb-114-`，各案例后缀时间依次为 `20261220T091427Z`、`20261220T091540Z`、`20261220T091705Z`、`20261220T092051Z`、`20261220T092236Z`、`20261220T092314Z`、`20261220T092354Z`、`20261220T092443Z`、`20261220T092503Z`。Case1、Case3 的最终复测路径为各自 `docs/evidence/unified-env-retest-8gb-114-retry-20261220T092956Z/`。

测试板 B 在 Case9 的默认 MindSpore 预检观测到 2,585 MB 空闲记账量，保护阈值为 6,144 MB，实测启动失败。保持阈值并运行 B4 专用 PyACL 静态 KV 完整入口，67.73 秒就绪，网页及网关探测成功，HTTP 200，输入 39 个词元、实际完成 2 个词元，回答「北京」，最高记账采样 6,969 MB。原始失败及成功证据分别为 `samples/case9/docs/evidence/unified-env-chat-8gb-114-20261220T092545Z/` 与 `unified-env-chat-8gb-114-20261220T092639Z/`。测试板 C 的默认 MindSpore 同期短生成最高记账采样为 18,839 MB。容量判断及未测量边界见 [Case9 内存容量验证](../../samples/case9/docs/18-memory-capacity-validation.md)。

## 测试板 A 正式版本同步后复查

2026-12-20，测试板 A（Ascend310B4 / 8T、8 GB）通过 Wi-Fi 恢复连接，并快进至公开提交 `6a48209655018a76b89de24d0cfb4577a1878465`。检查前 Git 跟踪文件无修改，未发现正在运行的案例 Python、ATC 或 ROS2 任务。NPU 健康状态为 `Alarm`，记账内存为 2,315 / 7,546 MB。

统一环境审计返回 0（`observed-pass`）：`ascend`、Python 3.9.25、ABI `cpython-39-aarch64-linux-gnu`、用户级 site-packages 禁用、CANN 8.0.0、驱动 25.2.0；45 项 Python 直接依赖的版本与导入、11 项系统依赖以及 PyACL 均通过，实际 pip 依赖冲突及重复分发版本均为 0。板端审计原始文件为 `tmp/revalidation-112/environment.json`。

| 案例 | 模型和数据校验 | 软件测试 | 运行入口及 NPU 验证 |
| --- | --- | --- | --- |
| 1 | 通过 | 通过 | Web 根页和健康接口 HTTP 200；代表性 ACL 推理通过 |
| 2 | 通过 | 通过 | 合成视频 NPU 检测跟踪通过 |
| 3 | 通过 | 通过 | Web 根页和状态接口 HTTP 200；DDSP 推理通过 |
| 4 | 通过 | 通过 | Web 根页、健康和 bootstrap 接口 HTTP 200；CompNet 推理通过 |
| 5 | 通过 | 通过 | Qt 离屏启动及 PyACL DFT 验证通过 |
| 6 | 通过 | 通过 | 感知 Web 根页 HTTP 200；ResNet18 NPU 预检通过 |
| 7 | 通过 | 通过 | 智能相册服务启动、停止及 ResNet50 NPU 推理通过 |
| 8 | 通过 | 通过 | Web 根页和健康接口 HTTP 200；YOLOv10n NPU 推理通过 |
| 9 | 数据通过；模型校验退出 1 | 退出 -7 | CLI 和 `npu-smi` 退出 -7；完整聊天服务未测试 |

Case1–8 上述通过项为 `observed-pass`，原始证据目录均为对应样例下的 `docs/evidence/unified-env-retest-8gb-112-postsync-20261220T124326Z/`。目录契约检查随复测执行，具体结果保存在各案例 `summary.json`；因随后 SSH 中断，本次未能读取并确认目录检查结果，暂记 `untested`。Case9 模型校验期间，日志写入返回 I/O 错误，随后汇总文件写入返回 `Errno 30: Read-only file system`，Python 测试、CLI 与 NPU 查询均被信号 7 终止。这是本次实际运行中断记录（`observed-fail`），存储根因及 Case9 模型内存状态尚待确认。SSH 端口仍可达，但连接在密钥交换阶段被重置；未继续执行聊天服务或修改系统。测试板 E 按用户要求保持暂停。

## 测试板 B 同规格替代板 Case9 复查

经用户确认，使用空闲的 测试板 B（Ascend310B4 / 8T、8 GB）继续 Case9，公开提交仍为 `6a48209655018a76b89de24d0cfb4577a1878465`。数据集和 21 个 8T 模型文件离线校验通过，CLI 入口正常；目录契约所需路径齐全，无 `dataset/`、`datasets/`、`reports/` 或案例 `tmp/` 等冲突目录。软件测试 206 项通过、3 条警告。

| 模型及后端 | 实测状态 | 结果 |
| --- | --- | --- |
| Qwen1.5-0.5B Chat / MindSpore | `observed-fail` | 启动退出 1，触发 HBM 保护；空闲记账量 2,419 MB，阈值 6,144 MB |
| Qwen2.5-0.5B Instruct / PyACL 静态 KV | `observed-pass` | 完整服务 67.64 秒就绪；网页、网关及问答 HTTP 200；输入 39、生成 2 个词元，回答「北京」；最高 NPU 记账内存 6,966 / 7,546 MB |

原始证据位于 测试板 B 的 `samples/case9/docs/evidence/unified-env-chat-8gb-114-postsync-20261220T125127Z/`（MindSpore）和 `unified-env-chat-8gb-114-postsync-20261220T125229Z/`（PyACL，含软件测试日志）。复测后服务已退出，Git 跟踪文件无修改。以上是 测试板 B 的独立实测，测试板 A 的存储故障及其未完成的 Case9 检查仍保留；测试板 E 保持暂停。
