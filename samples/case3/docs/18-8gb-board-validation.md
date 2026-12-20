# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。

| 检查项 | 实测结果 |
| --- | --- |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 模型与数据 | `observed-pass`，81 个 8T 运行文件和 `ddsp-demo` 通过 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，262 passed，1 warning |
| Web 入口 | `observed-pass`，`python scripts/run_webui.py`，`/api/v1/status` 和 `/` 均 HTTP 200 |
| 实际 NPU | `observed-pass`，`python tools/smoke_test_ddsp_om.py --model models/om/8T/Violin_mixed_float16.om --steps 2`，输出 amplitude 0.174420、state_norm 12.945077 |
| 物理 MIDI、扬声器及音频质量 | `untested` |

本地前端测试与构建通过，板端 14 个静态文件 SHA-256 与构建一致。Violin OM 的 SHA-256 为 `ad03f404012ddbadc0a98272615d25eaaac135a2766d4430f631fbb5554bd41a`。本轮未运行完整乐曲音频渲染或监听验收。

板端原始证据保存在 `docs/evidence/8gb-case-validation-20261220T033801Z/`，参见 `summary.json`、`pytest.log`、`entry-service.log`、HTTP 响应和 `representative-npu.log`。
