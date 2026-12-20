# 验证证据与保留策略

`docs/evidence/` 保存本地及昇腾 310B 验证产生的 ATC 日志、模型哈希、精度报告、WebUI 截图、测试音频、播放指标和音频库索引快照。

该目录默认忽略 Git，保留已有证据。模型下载、前端部署和源码整理期间应保留其中的文件。

新增证据按主题和板端档位存放，例如 `docs/evidence/webui/`、`docs/evidence/midi_ddsp/`、`docs/evidence/piano-ddsp/` 和 `docs/evidence/ascend8t/`。每份报告保留模型版本、SHA-256、命令或配置、时间及原始日志。WebUI 的 SQLite 索引可以根据任务元数据和音频产物重建。

详细 WebUI 测试流程、验收门限和 2026-08-04 昇腾 310B 实测记录见 [WebUI 验收](09-webui-acceptance.md)。对应原始 JSON 和截图保存在 `docs/evidence/webui/`。
