---
name: ascend310b-tutorial-writing
description: 新写、改写或审校 Ascend310 教材的理论章、实践案例、附录与配套课件。用于梳理学习路径、核对可运行示例、解释板端证据和检查教材产物。
---

# 昇腾310B教程写作

所有实践案例及配套课件按「技术背景 → 神经网络结构与原理 → 模型实测结果 → 程序架构 → 程序使用 → 程序测试」组织。Vibe Coding 同时提供 ChatGPT 和 DSH 两条可选路径。审校时按下方工作流逐项核对。

在 Ascend310 仓库中阅读根目录及编辑范围内的 `AGENTS.md`，再按[教程工作流](references/tutorial-workflow.md)确定稿件类型、核对来源并验证交付。

从 DSH 技能目录加载适用的专项技能。理论章用 `ascend310b-writing-theory`，实践案例用 `ascend310b-writing-case`，课件用 `ascend310b-writing-presentation`，站点用 `ascend310b-writing-vuepress`。

已加载 DSH 写作套件时，用 `ascend310b_writing_audit` 检查教材，用 `ascend310b_writing_record_audit` 核对案例记录，按需使用课件或站点工具。工具缺失时，直接核对源码并执行共享工作流中适用的仓库命令。
