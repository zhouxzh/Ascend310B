# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，规范入口及 `data/`、`docs/`、模型清单均存在，运行前后无旧数据、报告或临时目录 |
| 模型与数据 | `observed-pass`，2 个 8T OM、`face-demo` 通过固定清单 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，14 passed |
| Web 入口 | `observed-pass`，`python app.py --host 127.0.0.1 --port 15001`，`/api/health` 和 `/` 均 HTTP 200 |
| 实际 NPU | `observed-pass`，`scripts/benchmark_om.py` 对合成图像执行检测和 512 维特征提取，预热 1、采样 1、重复 1，ACL 调用分别为 23.000 ms、3.013 ms |
| 摄像头、真实考勤及准确率 | `untested`，未采集真人或真实考勤数据 |

前端由本地对应提交源码构建，5 项前端测试通过，3 个静态文件 SHA-256 与板端一致。原始日志位于板端 `docs/evidence/8gb-case-validation-20261220T033801Z/`，其中 `summary.json`、`pytest.log`、`face-smoke.json`、`representative-npu.log` 和 HTTP 响应分别记录检查结果。

迁移时归档了历史 `fusion_result.json`，板端记录为 `docs/evidence/layout-migration-20261220T033736Z.json`。发布前发现附录 3 课件明确将该 Git 跟踪文件用作 JSON 教学样例，因此恢复原有样例路径，并在 `docs/evidence/legacy-runtime/fusion_result.json` 保留归档副本，两份 SHA-256 均为 `6ee4bb194e0ecbe05b396e9f4007e9c22361ba0e972474c25687e187b2f11d5b`。后续运行生成的诊断文件仍遵守证据目录约定。
