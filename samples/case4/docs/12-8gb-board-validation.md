# 8 GB 开发板目录、资产与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 默认模型与数据 | `observed-pass`，41 个 8T 运行文件和 `palm-demo` 通过 SHA-256 校验 |
| 首轮板端 Python 测试 | `observed-fail`，271 passed、1 failed |
| 补齐离线资产后复测 | `observed-pass`，272 passed、6 warnings |
| Web 入口 | `observed-pass`，`python -m palmprint_workbench.api --host 127.0.0.1 --port 15004`，`/api/health`、`/api/bootstrap` 和 `/` 均 HTTP 200 |
| 实际 NPU | `observed-pass`，`compnet_tongji_600__8t__cann8.0.0__mixed_fp16.om` 单次合成张量 PyACL 执行，输出有限，资源成功释放 |
| 真人掌纹、摄像头及识别指标 | `untested` |

首轮失败发生在 `tests/offline/test_candidate_campaign.py::CandidateCampaignTests::test_known_runtime_assets_are_hash_verified`。默认板端下载仅包含运行资产。Tongji、IITD、REST 和 XJTU 闪光、自然光五个 CompNet 候选的 5 个 checkpoint 与 5 个 ONNX 缺失，离线审计返回 `blocked_asset`。通过固定 Hugging Face 版本 `542b706cf294ba922dd27fba56888119d9c5ffe4` 使用同一模型清单下载这 10 个文件，经字节数及 SHA-256 验证后复跑完整 pytest，272 项均通过。未改动测试断言或模型准入规则。

本地前端 35 项测试通过，构建的 3 个静态文件 SHA-256 与板端相同。原始证据位于板端 `docs/evidence/8gb-case-validation-20261220T033801Z/`。`pytest.log` 保留首次失败，`candidate-assets-diagnostic.json` 列出具体缺项，`optional-assets-retry.log` 记录补齐后的哈希，`pytest-retry.log`、`palm-smoke.json` 与 `followup-summary.json` 保存复测及推理结论。
