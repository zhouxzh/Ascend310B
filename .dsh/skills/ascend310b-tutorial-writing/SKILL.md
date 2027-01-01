---
name: ascend310b-tutorial-writing
description: 昇腾310B专用。仅在Ascend310仓库或用户明确指定昇腾310B任务时使用。新写、改写或审校 Ascend310 教材的理论章、实践案例、附录与配套课件。用于梳理学习路径、核对可运行示例、解释板端证据和检查教材产物。
---

# 昇腾310B教程写作

## 全书出版要求

本版教材的网页贡献者栏只显示“周贤中”。仓库保留全部贡献者记录。文章首发和更新日期按完整Git历史追溯文件改名，统一使用北京时间。不得逐篇手填日期或改写历史来调整网页显示。构建和发布时执行[双站署名与日期核对](../ascend310b-writing-vuepress/SKILL.md#本版署名与文章日期)。

理论章节、实践案例和附录（含各分区首页）必须自成一体。标题和加粗小标题写概念或学习任务，禁止用程序文件名组织讲解。文件名只在定位源码、执行命令或解释代码时出现。

正文不得链接实验记录、工程文档、原始日志、测试报告或审计材料，包括换名链接、脚注、相对路径和外部托管副本。将必要条件、操作、判断依据和排错方法直接写给读者，保留有教学意义的例子。工程记录留在维护目录。可按各章限制引用源码、配图、教材章节和正式参考资料。

运行全书审查，修正 `publication-engineering-link` 和 `publication-filename-heading`。逐项人工复核自动检查无法判断的链接用途和叙述方式。所有改动须交用户人工审核，未经确认不得认定通过或发布。

本技能仅适用于Ascend310仓库或用户明确指定的昇腾310B相关任务。在其他项目中不自动加载或套用本技能的规则。

所有实践案例及配套课件按「技术背景 → 神经网络结构与原理 → 模型实测结果 → 程序架构 → 程序使用 → 程序测试」组织。Vibe Coding 同时提供 ChatGPT 和 DSH 两条可选路径。审校时按下方工作流逐项核对。

在 Ascend310 仓库中阅读根目录及编辑范围内的 `AGENTS.md`，再按[教程工作流](references/tutorial-workflow.md)确定稿件类型、核对来源并验证交付。

从本插件加载适用的相邻技能。理论章用 [ascend310b-writing-theory](../ascend310b-writing-theory/SKILL.md)，实践案例用 [ascend310b-writing-case](../ascend310b-writing-case/SKILL.md)，课件用 [ascend310b-writing-presentation](../ascend310b-writing-presentation/SKILL.md)，站点用 [ascend310b-writing-vuepress](../ascend310b-writing-vuepress/SKILL.md)。

用本地执行器检查源码和运行仓库命令。只有文档可读时，仍可审校稿件，并逐项标明需要执行命令或上板验证的内容。
