# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 模型与数据 | `observed-pass`，20 个 8T 运行文件和 500 张 `coco-cn500` 课堂样本通过 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，254 passed、3 warnings |
| Web 入口 | `observed-pass`，`scripts/run_smart_album_service.sh` 限定本机 15007 端口启动，`/api/health` 和 `/` 均 HTTP 200，停止命令退出码 0 |
| 实际 NPU | `observed-pass`，正式 `ModelManager.encode_image` 使用 `resnet50_feature__npu__mixed_fp16` 对合成图像输出 2048 维有限向量 |
| ESP32 显示、完整图文检索质量 | `untested` |

板端原始证据位于 `docs/evidence/8gb-case-validation-20261220T033801Z/`，包括 `summary.json`、`album-health.json`、`entry-launch.log`、`entry-stop.log`、`pytest.log`、`representative-npu.log`。
