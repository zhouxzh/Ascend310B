# 8 GB 开发板案例 1–8 目录与运行验收审计

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、标称 8 GB，Linux `MemTotal=7727148 kB`、NPU 记账总量 7546 MB）依次验证案例 1–8。固定源码为 GitHub 提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`，CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25 / `cpython-39-aarch64-linux-gnu`、`PYTHONNOUSERSITE=1`。设备一直为已知 `Health: Alarm` 状态，测试依据实际执行结果判定。先等待板上已有 Case6 作业完成，再顺序执行；未重启开发板。

## 目录与运行入口矩阵

目录核对以 [`samples/CASE_LAYOUT.md`](../../samples/CASE_LAYOUT.md) 为准。八个案例测试前后均存在正式 README、文档索引、`models/manifest.json`、`data/` 及两类下载入口，无根目录 `dataset/`、`datasets/`、`reports/`、`tmp/`、`doc/` 或嵌套 `data/dataset(s)/`，8T 模型标记均正确。缺失的案例源码通过固定 Git 提交扩展稀疏检出。Case6 旧数据和报告在作业完成后迁移，保留回滚 stash；Case1 的历史 `fusion_result.json` 已归档，原有附录 3 教学样例路径经发布检查确认后恢复。

| 案例与详细记录 | 目录 | 默认模型校验 | 最终数据校验 | 板端测试 | 运行入口 | 实际 NPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [1 智能考勤机](../../samples/case1/docs/11-8gb-board-validation.md) | 通过 | 2 文件 | 通过 | 14 通过 | HTTP 200 | 检测、512 维特征通过 |
| [2 目标跟踪检测](../../samples/case2/docs/12-8gb-board-validation.md) | 通过 | 21 文件 | 通过 | 8 通过 | 合成视频退出 0 | SSD 检测与跟踪通过 |
| [3 智能电子琴](../../samples/case3/docs/18-8gb-board-validation.md) | 通过 | 81 文件 | 通过 | 262 通过 | HTTP 200 | DDSP 两步推理通过 |
| [4 掌纹识别](../../samples/case4/docs/12-8gb-board-validation.md) | 通过 | 41 文件 | 通过 | 首轮 1 失败，复测 272 通过 | HTTP 200 | CompNet 合成张量通过 |
| [5 智能数据采集分析仪](../../samples/case5/docs/10-8gb-board-validation.md) | 通过 | 2 文件 | 通过 | 255 通过、1 跳过 | Qt 离屏启动 | 首次缺 `aclruntime` 失败，安装后正式 DFT 数值与分析线程复测通过 |
| [6 智能小车](../../samples/case6/docs/20-8gb-board-validation.md) | 通过 | 2 文件 | 通过 | 93 通过 | HTTP 200 | ResNet18 场景分类通过 |
| [7 智能相册](../../samples/case7/docs/10-8gb-board-validation.md) | 通过 | 20 文件 | 500 张通过 | 254 通过 | HTTP 200 | ResNet50 图像向量通过 |
| [8 实时手势识别](../../samples/case8/docs/12-8gb-board-validation.md) | 通过 | 12 文件 | 联网中断，离线缓存 340 张通过 | 18 通过 | HTTP 200 | YOLOv10n 手势推理通过 |

默认 8T 模型清单合计 181 个文件均通过字节数及 SHA-256 校验。最终板端测试合计 1176 通过、1 跳过；Case4 首轮缺少离线资产、Case5 首轮缺少运行时 Python 扩展以及 Case8 联网数据中断的失败记录均保留。Case5 安装经验证的 `aclruntime 0.0.2` 后，正式 DFT 数值验证和分析线程复测通过，八个案例的代表性 NPU 入口均已完成实际执行。各案例的原始记录及具体命令见其自身工程文档，板端原始日志均位于各自 `docs/evidence/8gb-case-validation-20261220T033801Z/`，未纳入 Git。

本轮为目录、软件与有限输入运行验证，真实传感器、运动控制、真人生物识别、音频监听、摄像头和完整精度等尚未执行。Case9 容量验证已在[独立内存验证记录](../../samples/case9/docs/18-memory-capacity-validation.md)中覆盖 8、16、24 GB，沿用原实测结论。
