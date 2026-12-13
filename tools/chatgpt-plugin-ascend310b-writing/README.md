# 昇腾310B教材与技术文档写作套件

本套件仅适用于Ascend310仓库或用户明确指定的昇腾310B相关任务。其他项目不自动加载本套件的写作规则。

本地插件包包含写作技能与教材审计MCP，以及可编辑的Graphviz示例。

## 选择写作任务

- 编写教材时，先确定学生要完成的任务，再按理论、案例、附录或课件选择相应技能。缺少全书计划时可以直接核对现有教材、代码与验证记录。
- 编写[工程文档](skills/ascend310b-writing-docs/SKILL.md)时，先确认运行入口和文档索引。编写[接口参考](skills/ascend310b-code-docs/SKILL.md)时，对照实现、测试和命令行参数。
- [教材润色](skills/ascend310b-writing-academic/SKILL.md)处理概念解释、示范、术语和实测结论。保留原始数据、条件与来源。

## 图表与绘图

- [教程写作技能](skills/ascend310b-tutorial-writing/SKILL.md)用于新写、改写和审校 Ascend310 理论章、实践案例、附录与配套课件。
- [教材图表规范](skills/ascend310b-writing-dot/references/textbook-figures-and-tables.md)涵盖每页从图1、表1开始、跨章节引用、表题置顶居中及半页A4版面。
- [DOT绘图技能](skills/ascend310b-writing-dot/SKILL.md)提供彩色直角流程图和解码块示例。
- [网络结构图技能](skills/ascend310b-writing-network-diagrams/SKILL.md)说明如何根据模型配置、源码或ONNX核对拓扑与张量。

插件沿用写作套件的文稿图标。`composerIcon` 和 `logo` 指向 `assets/icon.png`，编辑源为同目录的 `icon.svg`。更新后重新导出PNG，并检查缩小后的辨识度。

## 安装

在Ascend310根目录运行以下命令。MCP需要Node.js 20或更高版本。

```powershell
npm ci --prefix tools/chatgpt-plugin-ascend310b-writing
codex plugin marketplace add (Get-Location).Path
codex plugin add ascend310b-writing-suite@ascend310-local
codex plugin list --marketplace ascend310-local
```

在ChatGPT桌面端或Codex的新聊天中选择“昇腾310B教材与技术文档写作套件”。教材工具的 `root` 填Ascend310检出的绝对路径，也可以从桌面执行环境传入 `TUTORIAL_WRITING_ROOT`。Graphviz、VuePress及LaTeX依赖对应工作区工具链。

## 本地验证

在仓库根目录运行以下命令。最后两项需要安装绘图依赖的 Python 环境。

```powershell
npm test --prefix tools/chatgpt-plugin-ascend310b-writing
npm run skills:check
python -B tools/chatgpt-plugin-ascend310b-writing/skills/ascend310b-writing-network-diagrams/scripts/diagram.py test
python -B tools/chatgpt-plugin-ascend310b-writing/skills/ascend310b-writing-network-diagrams/scripts/diagram.py test --adapter case4 --root .
```

调用 `ascend310b_writing_audit` 时，`scope=book`、`experiment`、`appendix`、`presentation` 和 `misc` 只统计对应稿件。检查站点配置、样例工程文档和跨目录问题时使用 `scope=all`。发布前还需执行全仓库检查并取得用户的预览确认。

## 来源

由 `dsh-writing-suite` 的 `c5ad14529f3b55fbfee7a28ac0093754fd3efada` 及当时工作树的文风审计和神经网络图规则移植。该包沿用上游的stdio MCP和技能资源，适配本地插件清单。DSH侧栏与Host注册由原套件维护。来源及许可证见[SOURCE.md](SOURCE.md)和[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
