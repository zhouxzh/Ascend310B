# 8 GB 开发板目录、数据与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 模型 | `observed-pass`，12 个 8T 运行文件通过 SHA-256 校验 |
| 首轮联网数据下载 | `observed-fail`，HaGRID 上游范围请求进展缓慢，取得 23 张后主动结束本轮下载，退出码 -15；随后校验因缺 `data/manifest.json` 退出 1 |
| 离线缓存补齐后数据校验 | `observed-pass`，340 张及标注全部通过原始固定清单 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，18 passed、9 warnings |
| Web 入口 | `observed-pass`，`python scripts/webrtc_om_app.py --host 127.0.0.1 --port 15008 --strict-port`，`/health` 和 `/` 均 HTTP 200 |
| 实际 NPU | `observed-pass`，正式 `AclModel.infer` 执行 `YOLOv10n_gestures.om`，输出 `(1,300,6)` 且全部有限 |
| 摄像头、真实手势准确率和流式性能 | `untested` |

数据索引来自 `zhouxzh/Ascend310B-Datasets@90037e3b3450963f0608ac5f31d0777b9e0de82c`，`hagrid340.json` SHA-256 为 `72f742960552f2851fbc4b1681462f29802ef1adfaaa780e03437e7698f751d6`，`manifest.json` 为 `ff9acc4280f1e8d4a9eef178bf128300719d343dd35620dc7fb5e26e8cb6f7e2`。使用已完成原始 `--check` 的 24 GB 板缓存补齐，首个从 16 GB 板发起的缓存传输发生 SSH 断开，保留失败情况；随后从 24 GB 板重新传输成功。含两份清单的 342 个文件共 468,247,195 字节，在临时工作区校验后保留 24 个已存在且哈希一致的文件，补齐 318 个缺失文件，最终 `python scripts/download_datasets.py --check` 成功。该数据恢复为可审计的离线缓存验证，联网下载完成情况仍为失败。上游许可见 [HaGRID 原始许可](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/license/en_us.pdf)。

原始证据位于板端 `docs/evidence/8gb-case-validation-20261220T033801Z/`，`dataset-download-interruption.txt`、`dataset-check.log` 保留首次尝试，`hagrid-cache-transfer.json` 含全部文件哈希，`dataset-check-retry.log` 与 `followup-summary.json` 保存补齐情况。NPU 运行日志及 HTTP 响应与 `pytest.log` 同目录。
