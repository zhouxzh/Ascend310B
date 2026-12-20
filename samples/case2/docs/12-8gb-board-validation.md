# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 模型与数据 | `observed-pass`，21 个 8T 运行文件和 `coco32` 通过 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，8 passed |
| 实际 NPU 运行入口 | `observed-pass`，`scripts/tracking_app.py --device npu --source <合成视频> --model models/om/8T/ssd320_mobilenetv4_conv_large.om --no-display`，退出码 0 |
| 实时摄像头、WebRTC、检测准确率 | `untested` |

测试视频是 20 帧、320×240、10 FPS 的合成矩形视频；实际运行日志明确显示 `Using device: npu`，输出形状为 `(1,4,3234)` 和 `(1,81,3234)`。有限视频到达末尾后正常退出。该结果证明入口、解码与跟踪流水线可执行，尚未进行真实目标召回或跟踪准确率测量。

原始证据位于板端 `docs/evidence/8gb-case-validation-20261220T033801Z/`，包括 `summary.json`、`synthetic.avi`、`entry-npu.log`、`models-check.log`、`dataset-check.log` 和 `pytest.log`。
