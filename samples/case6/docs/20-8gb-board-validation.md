# 8 GB 开发板目录与运行验收

2026-12-20 在 192.168.1.112（Ascend310B4 / 8T、8 GB，CANN 8.0.0、driver 25.2.0、`ascend` Python 3.9.25）测试 GitHub 固定提交 `ead9df4b4f1aed6b010feb2c3db20617fdce948c`。先等待已有 ESANet 480×640 数据集评测 654/654 完成，退出码 0，随后才进行迁移和本轮案例测试。

| 检查项 | 实测结果 |
| --- | --- |
| 目录迁移 | `observed-pass`，18 项旧资产迁入 `data/`、`docs/evidence/`，两份旧路径脚本已保存至回滚 stash `61f2b5353a49b687708dbd9b30fc1cec03ed83ed` |
| 目录契约 | `observed-pass`，运行前后无旧数据、报告或临时目录 |
| 默认模型与数据 | `observed-pass`，2 个 8T 运行文件及 `lane-demo` 通过 SHA-256 校验 |
| 板端 Python 测试 | `observed-pass`，93 passed |
| 实际 NPU | `observed-pass`，使用正式 `vision.scene_classifier.AscendModel` 执行 `models/om/8T/resnet18_scene.om`，合成输入得到 5 维有限输出 |
| Web 入口 | `observed-pass`，`python app.py --host 127.0.0.1 --port 15006`，`/` HTTP 200 |
| 底盘运动、真实传感器导航 | `untested`，本轮不发运动控制指令 |

旧 `datasets/nyuv2` 移入 `data/nyuv2`，原始报告合入 `docs/evidence/`。旧脚本的差异仅为先前数据及报告路径，stash 后使用当前提交的规范路径。迁移详情位于板端 `docs/evidence/layout-migration-20261220T033736Z.json`。本轮证据位于 `docs/evidence/8gb-case-validation-20261220T033801Z/`，包括 `summary.json`、`entry-npu-preflight.log`、`pytest.log`、`entry-service.log`。

先前独立 ESANet 评测原始报告保留于 `docs/evidence/8T/npu/esanet/esanet_nyuv2_eval_480x640_8gb.json`，与本轮 ResNet18 验收分开。
