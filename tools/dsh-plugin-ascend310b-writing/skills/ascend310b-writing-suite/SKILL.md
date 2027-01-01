---
name: ascend310b-writing-suite
description: 昇腾310B专用。仅在Ascend310仓库或用户明确指定昇腾310B任务时使用。为 Ascend310 教材和工程文档选择写作技能。用于跨章节、代码、图表和站点的综合任务或尚未明确文稿类型的请求。
---

# 昇腾310B教材与技术文档写作套件

改图必须先按 [DOT 教学信息核对要求](../ascend310b-writing-dot/SKILL.md#改图前后逐项核对教学信息) 对照原图和依据逐项检查。禁止为减少留白、适应半页或投影尺寸而删减信息。版面检查与内容验收分开记录。

## 全书出版要求

理论章节、实践案例和附录（含各分区首页）必须自成一体。标题和加粗小标题写概念或学习任务，禁止用程序文件名组织讲解。文件名只在定位源码、执行命令或解释代码时出现。

正文不得链接实验记录、工程文档、原始日志、测试报告或审计材料，包括换名链接、脚注、相对路径和外部托管副本。将必要条件、操作、判断依据和排错方法直接写给读者，保留有教学意义的例子。工程记录留在维护目录。可按各章限制引用源码、配图、教材章节和正式参考资料。

运行全书审查，修正 `publication-engineering-link` 和 `publication-filename-heading`。逐项人工复核自动检查无法判断的链接用途和叙述方式。所有改动须交用户人工审核，未经确认不得认定通过或发布。

本技能仅适用于Ascend310仓库或用户明确指定的昇腾310B相关任务。在其他项目中不自动加载或套用本技能的规则。

先读取当前仓库的 `AGENTS.md`。教材审计向 `ascend310b_writing_audit` 传入当前检出的绝对路径 `root`。按任务选择一个主写作技能，再加载必要的辅助规则。

- 教材正文、案例、附录和课件从[教程写作](../ascend310b-tutorial-writing/SKILL.md)开始。跨章节规划用[课程规划](../ascend310b-curriculum-planning/SKILL.md)。
- 样例操作、部署、验证和排障用[工程文档](../ascend310b-writing-docs/SKILL.md)。函数、参数、返回值和命令行参考用[代码文档](../ascend310b-code-docs/SKILL.md)。
- 已有教材的语言和解释质量用[中文教材润色](../ascend310b-writing-academic/SKILL.md)。跨文稿一致性与发布前检查用[公共规则](../ascend310b-writing/SKILL.md)。
- 图号、表号、表题、正文引用和插图尺寸参见[教材图表规范](../ascend310b-writing-dot/references/textbook-figures-and-tables.md)。
- Graphviz流程图参见[DOT绘图](../ascend310b-writing-dot/SKILL.md)，网络拓扑参见[网络结构图](../ascend310b-writing-network-diagrams/SKILL.md)。
- 中文技术正文先用 `ascend310b_writing_style` 查套话。检查“模型合同”等误译，按具体含义改为“输入输出约定”“模型接口”或“运行条件”。保留原作者有效的背景、例子和技术信息。

修改教材后在VuePress中查看受影响的页面。交付相应预览链接，等作者确认后再按仓库规定发布。自动审计、板端实测和作者的视觉审核分别记录。
