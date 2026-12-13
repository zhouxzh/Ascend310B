---
title: "附录 4：Vibe Coding"
author: [周贤中]
date: 2026-08-31
subject: "昇腾310B教程补充材料"
keywords: [Vibe Coding, DSH, Codex, Skill, Agent, 昇腾310B, 代码审查]
lang: zh-cn
---

# 附录 4：Vibe Coding

> **本章导读**
> 目标：掌握Vibe Coding的基本流程，并通过三个连续练习完成本地计算、310B板端复现和实验记录审计。
> 环境：控制机使用Anaconda中的普通Python环境；310B练习显式使用`base`，正式案例仍使用`ascend`。
> 数据：脚本内置的5天学习时长数组，不依赖case、模型或数据集。
> 输出：控制机与8T开发板的统计图、板端运行结果，以及通过审计的`study_minutes_record.md`。

Vibe Coding是用自然语言描述目标，由AI Agent写代码并运行，人负责审查和验证。教材审校可以在ChatGPT/Codex本地工作区或DSH桌面版中完成。本附录用DSH演示板端操作。本附录以基础流程为主线，随后提供调试插件参考和可选CPU频率实验，不要求提前掌握完整Python语法。

## Vibe Coding 是什么

Vibe Coding 的基本流程是：人负责目标、边界和结果，Agent 负责代码生成、运行和修改。它的完整循环是：

```text
定义问题 -> 要求最小版本 -> 运行 -> 反馈真实结果 -> 追问 -> 验证
```

每一步都有明确负责人。你要先说明读取范围、目标、输出位置和禁止动作，再检查Agent给出的计划是否只修改指定文件。Agent负责生成最小代码、展示运行命令、返回真实输出，并解释输入、计算和保存结果的关键语句。代码运行后，你要核对数值与文件是否一致，确认没有越界修改或泄露Key，再决定是否接受这一轮结果。

Vibe Coding 适合探索代码、生成初稿、解释报错和快速迭代。它不适合在完全看不懂代码、不了解文件边界或没有验证方法时直接信任结果。

参考教程：

- [datawhalechina/easy-vibe](https://github.com/datawhalechina/easy-vibe)：从零开始学 AI 编程，用“先看示例 + 自己动手做”组织课程。
- [datawhalechina/vibe-vibe](https://github.com/datawhalechina/vibe-vibe)：系统化的 Vibe Coding 教程，强调从“写代码”转向“对话式创作”。

## Agent与DSH基础

AI Agent不是某个具体产品名，也不是“聊天机器人”的同义词。普通聊天模式通常只返回回答；Agent模式则让模型在目标、工具、状态和权限边界内循环决策。它可能读取文件、运行命令、修改代码或搜索网页，但具体能做哪些操作取决于产品开放的权限。

一个Agent通常由大模型、工具接口、状态与上下文、控制循环以及权限与工作区共同构成。大模型理解任务并决定下一步行动，工具接口负责执行文件、命令或网络操作，状态保存目标、历史结果和当前计划。控制循环把计划、工具调用和真实结果连接起来，权限与工作区则限定可见文件和可执行动作。缺少工具、状态或控制循环时，产品可能只是聊天界面或代码补全器。

通用对话产品中，ChatGPT的普通聊天模式只生成回答；开启工具调用或代理能力后，可以在产品权限内搜索、操作文件或执行任务。面向软件工程的Agent还包括Claude Code和OpenHands：前者以命令行方式读取代码仓库、修改文件并运行测试，后者提供可连接容器和工作区的开源Agent平台。

GitHub Copilot和Cursor属于AI开发工具。两者都包含补全、聊天和Agent等不同模式，但补全器不是Agent，IDE本身也只是承载工具的软件形态。只有进入Agent模式并在受控环境中读取结果、继续决策时，才具备Agent式执行能力。

DSH是本地Agent执行环境，把模型、工具、状态、控制循环和工作区权限组合在一起。判断一个模式是不是Agent，要看它是否能在权限内自主选择动作、调用工具、读取真实结果并据此继续执行，而不是看它是否提供聊天框。

DSH的工作方式是一个循环：理解目标，制定计划，调用工具，看到结果，再调整计划。如图1所示，工具返回结果后，Agent 判断是否达到目标。达到目标时，Agent 汇报结果，由你审查并验证。

![DSH调用工具与复查结果的流程](./img4/dsh-tool-review.png){width=66% .center style="width:min(100%,26rem);height:auto"}

*图1　DSH调用工具与复查结果的流程*

板端示例使用DeepSeek和DSH。若只想练习教材审校，可以直接阅读[写作技能的安装与使用](#src-appendix-appendix4-writing-skills)。模型 API 成本会随厂商调整，实际以官网为准。

## DSH桌面版安装与插件配置

### 板端练习使用的桌面环境

板端练习使用 **DSH 桌面版**（DeepSeek Harness Desktop）。它是带图形界面的安装包，模型、工作区、插件和 Skill 都在界面里配置，启动桌面版本身无需另装Node.js。课程环境由管理员或本地助手准备。

**表1　DSH的安装与运行方式**

| 方式 | 学生需要准备 | 常见问题 | 课程是否采用 |
| --- | --- | --- | --- |
| **DSH 桌面版** | 下载安装包，双击安装 | 几乎没有环境依赖 | **采用** |
| `npx` / `npm` 安装 | Node.js、npm、网络代理、PATH | 版本冲突、命令找不到、公司网络装不上 | **不再介绍** |
| 源码运行 | Git、Node、pnpm、构建工具 | 步骤多，出错点分散 | 仅插件开发者使用 |

> **不要再用 `npx` 安装 DSH。** 课堂上出现的“命令找不到”“装完打不开”“版本和老师不一样”，绝大多数都来自这一步。桌面版已经把运行时打包好了。

### 安装桌面版

1. 从课程提供的官方安装包获取 Windows x64 版本，文件名类似 `DeepSeek Harness Setup <版本>.exe`；也可以从官方仓库了解版本与文档：<https://github.com/deepseek-ai/deepseek-harness>。
2. 双击安装包，按默认选项安装到当前用户目录。若 Windows 弹出 SmartScreen，先确认安装包来自课程或官方渠道，再选择“更多信息，再选择“仍要运行””。
3. 安装完成后从开始菜单启动 **DeepSeek Harness**。首次启动会自动创建用户配置目录 `%USERPROFILE%\.dsh`。
4. 打开 `设置中的“关于”`，确认版本号。本教材验证的版本是 **0.2.1-rc.2**；版本不同不影响本附录的界面操作，但插件工具名以实际安装为准。
5. macOS 学生使用课程提供的 macOS 安装包，步骤相同：拖入“应用程序”、首次打开允许、确认版本。

安装完成后**不需要**再执行 `npm install`、`npx` 或 `pnpm`。如果终端里还在跟着旧教程敲这些命令，直接跳过。

### 配置模型与工作区

DSH 需要两样配置才能开始工作：模型 API Key 和工作区。

1. 到 DeepSeek 开放平台申请 API Key：<https://platform.deepseek.com/>。
2. 在 DSH 中点开 `设置中的“模型”`，粘贴 API Key 并保存。
3. 回到主界面，点击工作区选择器，选择本仓库根目录：

```text
开发机：选择自己克隆的教材仓库根目录
昇腾 310B 板端：选择教师指定的课程工作区
```

4. 新建一个会话，先问一句：

```text
请告诉我当前工作区路径，以及你加载了哪些 skill。
```

只有回答的路径是本仓库，才继续后面的任务。

![DSH 桌面版主界面](./img4/dsh-webui-main.png)

*图2　DSH 桌面版主界面*

API Key 只保存在本地设置里，不要写进教程、代码、聊天内容或 GitHub。

## 在两种工作区中使用昇腾310B写作技能 {#src-appendix-appendix4-writing-skills}

本节的技能仅用于Ascend310仓库或明确指定的昇腾310B任务。在其他项目中，不要自动套用这里的命名、版式和验收规则。

假设你刚改完本附录，想知道示例命令能否照着执行，图片链接有没有断开。前一个问题需要对照安装脚本和运行条件，后一个问题可以交给程序逐项检查。**技能**（Skill）用一份 `SKILL.md` 说明该读哪些文件、按什么顺序核对。**工具**执行具体检查，返回文件位置和问题。能读到技能说明，只能证明工作区有这份规则。

如图3所示，用ChatGPT/Codex或DSH都可以完成教材审校。选自己使用的一条路径即可。后面的板端练习使用DSH调试插件，单独安装写作套件就能完成本节的审校练习。

![两种工作区中的教材审校步骤](./img4/writing-review.png){width=64% .center style="width:min(100%,25rem);height:auto"}

*图3　两种工作区中的教材审校步骤*

### 在ChatGPT/Codex中安装昇腾310B写作套件 {#src-appendix-appendix4-codex-install}

在能操作本地文件和插件的 ChatGPT 桌面端或 Codex 中打开课程仓库 `Ascend310`，在对话框里说一句话。

> 请从当前课程仓库安装并启用昇腾310B教材与技术文档写作套件，用它只读检查附录 4，告诉我安装的版本和检查结果。

如果这节课还要分析板端日志，也可以一次装好两个插件。

> 请从当前课程仓库安装并启用昇腾310B写作套件和昇腾310B调试插件，分别用附录 4 和一段模拟日志验证工具能用，不要连接开发板。

让助手处理依赖、登记本地插件市场和检查启用状态。若桌面端提示授权，先核对插件名称和来源。若提示刷新会话，新建对话后继续验证。写作套件应能返回附录扫描结果，调试插件应能解析模拟日志。仅看到插件名称时，还需要确认工具调用成功。

如果对话只能接收粘贴的文字，先切换到能访问课程仓库的本地工作区。没有安装权限时，请课程管理员预装。

### 在DSH中加载项目技能与插件 {#src-appendix-appendix4-dsh-install}

DSH打开仓库后优先读取 `.dsh/skills/`。例如，教程写作入口位于 `.dsh/skills/ascend310b-tutorial-writing/SKILL.md`。已克隆的仓库包含项目副本。使用预装的课程环境时，先在插件页面确认写作套件与调试插件已启用。

如果缺少工具，可请课程管理员按[DSH写作套件说明](https://github.com/zhouxzh/dsh-writing-suite)准备写作环境。需要板端练习时，在能操作本地仓库的助手中提出请求。

> 请按课程仓库的说明为 DSH 桌面版安装昇腾310B调试插件，检查安装结果和项目技能是否同步，保留我已有的配置和本地修改。

安装后重启 DSH 并打开课程仓库。更新项目技能只会刷新工作区里的文件。若工具仍不可用，让助手分别核对插件启用状态和技能副本。

### 根据写作任务选择技能 {#src-appendix-appendix4-skill-guide}

同一段推理程序可以写进教材，也可以写进运行手册。教材要解释为什么这样处理输入，手册要告诉读者从哪个目录执行哪条命令。先确定读者需要完成什么，再选主技能。昇腾310B写作套件2.1.0包含18个技能，名称都以 `ascend310b-` 开头。DSH可直接从项目目录选择对应专项技能。

- **确定任务和学习目标。** 跨文稿任务从 `ascend310b-writing-suite` 入口分配。编排多章先修关系用 `ascend310b-curriculum-planning`，准备一节课的讲解与练习用 `ascend310b-tutorial-writing`。
- **编写教材。** 理论章和附录用 `ascend310b-writing-theory`，实践案例用 `ascend310b-writing-case`，配套课件用 `ascend310b-writing-presentation`。已有段落需要补充解释、核对引用或精简措辞时用 `ascend310b-writing-academic`。
- **编写工程文档。** 运行步骤、部署、验证和排障用 `ascend310b-writing-docs`。解释函数参数、返回值和命令行选项用 `ascend310b-code-docs`。
- **绘制技术图。** 选图时用 `ascend310b-diagram-design`，画Graphviz流程图用 `ascend310b-writing-dot`，从ONNX核对网络结构用 `ascend310b-writing-network-diagrams`，检查TikZ框图连线用 `ascend310b-writing-neural-diagram`。
- **检查排版和发布条件。** 源文档格式用 `ascend310b-writing-markdown`，网站导航和页面用 `ascend310b-writing-vuepress`，教材PDF用 `ascend310b-writing-latex`，跨文件一致性与发布检查用 `ascend310b-writing`。
- **整理技术交底材料。** 需要向专利代理师说明技术方案时用 `ascend310b-patent-disclosure`。常规教材和实验记录无需加载这项技能。

### 练习：核对本附录的插件信息 {#src-appendix-appendix4-skill-practice}

在选定的工作区新建会话，输入下面的请求。这项练习只读取仓库文件，不需要开发板。

```text
使用 ascend310b-writing-theory 审校 src/appendix/appendix4.md，不修改文件。
对照 .agents/plugins/marketplace.json 和写作插件的 package.json，
查出写作套件的市场名、插件名和运行环境要求，注明依据。
调用 ascend310b_writing_audit，root 使用当前仓库的绝对路径，scope 使用 appendix。
先报告扫描文件数和错误数，再单独列出 appendix4.md 的问题及行号。
如果工具不可用，请说明实际查过哪些文件，哪些检查没有执行。
```

先看工具调用记录，再看回答。市场清单应能解释 `@ascend310-local` 的来源，插件的 `package.json` 中可查到 `name` 和 `engines.node`。再打开返回的行号，判断提示是否需要修改。例如，检查器可能提示中西文间距，但附录标题必须保留规定的空格和标点。

`scope=appendix` 检查整个附录分区，返回的文件数包含分区索引。只审校附录4时，按文件路径筛选结果。改查理论章、案例和课件时分别使用 `book`、`experiment` 和 `presentation`。发布前用 `all` 检查全仓库，并打开受影响的页面检查图片、公式和导航。

再试一次，把任务换成“核对样例的启动命令”。这时只换审计范围还不够，读者需要知道命令能否在指定目录找到入口、参数是否存在。

```text
使用 ascend310b-writing-docs 只读检查 samples/case4/README.md。
找到一条服务启动命令，说明从哪个目录执行，并对照入口源码检查参数。
给出文档和源码位置。不要启动服务，不要连接开发板。
```

检查回答能否把命令中的参数逐一对应到代码。即使每个参数都存在，也只能说明文档与源码一致。服务能否启动、能否执行NPU推理，还需要各自的运行记录。

## DSH操作与安全 {#src-appendix-appendix4-dsh-operation-safety}

以下界面说明对应DSH桌面版。使用其他工作区时，同样要在执行前核对工作目录、操作对象和写入范围。

### 界面与常用操作

左侧会话栏用于新建和切换任务，中部消息区显示对话及每一步工具调用，底部输入框用于描述目标、边界和验收条件。工作区选择器决定Agent能够读写哪个目录，开始前应确认是`Ascend310`；模型、工作区、插件和Skill集中在设置中配置。工具执行卡片会显示读取、编辑或运行了什么，任务结束后应先核对真实工具结果，再接受Agent的总结。

### 安全规则

Agent 能做的事情和真人操作电脑一样有后果。看不懂的命令、不确定的文件修改，都可能破坏课程项目或系统环境。使用 DSH 时遵守五条规则：

1. 先看计划，再批准执行。
2. 只修改工作区里的指定文件。
3. 不执行删除、格式化、上传、系统级安装等危险命令。
4. 不把 API Key 写进代码、文档或 GitHub。
5. 结论必须能从文件内容或命令输出中验证。

常见风险与应对：

**表2　编程工具的操作风险与处理**

| 风险 | 表现 | 应对 |
| --- | --- | --- |
| 选错工作区 | DSH 找不到文件，或修改了别的目录 | 先问当前工作区路径，再重新选择 |
| 危险命令 | Agent 要删除文件、安装依赖或改系统配置 | 停下来，要求解释，确认后再继续 |
| 生成看不懂的代码 | 代码能运行，但自己讲不清每一行 | 让 DSH 逐行解释，能复述后再验收 |
| Key 泄露 | API Key 出现在代码或文档中 | 删除 Key，重新生成，绝不提交 |
| 长任务失控 | Agent 连续修改多个文件 | 拆成小任务，每步检查一次结果 |

## 提示词与审查方法 {#src-appendix-appendix4-prompts-review}

### 提示词结构

**表3　提示词的组成和例子**

| 要素 | 要求 | 示例 |
|---|---|---|
| 目标 | 说明要做什么 | 计算 5 天学习时长并画出柱状图 |
| 输入 | 明确由谁提供内容 | 提示词中的 `[25, 40, 30, 50, 35]`，不依赖仓库数据 |
| 输出位置 | 说明文件保存到哪里 | 个人临时学习目录中的 `study_minutes.py` 与 `study_minutes.png` |
| 约束 | 说明允许和禁止的操作 | 仅 `numpy`、`matplotlib`，不安装依赖、不读 case、不访问网络 |
| 验收标准 | 说明怎样算完成 | 数值为 180/36.0/50/25，PNG 有 5 根对应的柱子 |

好的提示词让 Agent 少猜测。坏的提示词只有一句话，例如“帮我分析一下”，这时 Agent 可能选错文件、改变工作区或生成无法验证的结论。

### 审查清单

每完成一轮，不要只盯着最后一张图，而要按 Agent 做事的顺序检查：

1. 先看计划。它是否说明要读取什么、运行什么、把结果写到哪里？如果这些还不清楚，就先不批准执行。
2. 再看命令和文件边界。每条命令是否看得懂？它会不会覆盖原文件、删除内容，或者访问工作区之外的位置？
3. 然后看代码。输入数组在哪里，统计量由哪一行算出，图片由哪一行保存？遇到看不懂的语句，让 Agent 逐行解释，不要直接接受。
4. 检查输出是不是这一次真实运行产生的。终端数值能否从输入数组算出来，图中的柱子和平均值线是否与这些数值一致？
5. 检查安全边界。有没有在未说明的情况下安装依赖、上传文件或暴露 Key？一旦发现，先停下来处理，不要继续尝试。
6. 最后看记录。读图、改图、重跑和最后结论是否都能对应到具体步骤？如果只留下结果，没有留下修改过程，下次就很难判断 Agent 到底改了什么。

## 三个连续练习 {#src-appendix-appendix4-continuous-exercises}

三个例子共用同一组学习时长数据，依次完成控制机计算、310B板端复现和实验记录审计。

### 第一个例子：在控制机计算并生成图表 {#src-appendix-appendix4-first-example}

第一次练习不应要求学生知道某个 case 的目录、模型格式或数据字段。公开入门课程通常先让学习者完成一个可见的小结果，再逐步引入项目结构和数据：`easy-vibe` 用简单游戏建立第一次反馈，`vibe-vibe` 将首个练习设计为短时间内可打开的网页。本课程采用同一原则，但把题目换成一张由**内置数字**生成的学习时长统计图。

练习数据直接写在脚本中：5 天的学习分钟数。学生不需要下载数据集、连接开发板或认识案例目录，却能看到两种可验证的结果：终端中的总时长、均值、最大/最小值，以及保存到本地的柱状图。这比纯打印一行“Hello”多了一层真实计算，也比直接进入案例数据更容易理解。

#### 第一轮：计算并生成一张图

在 DSH 中输入：

```text
先告诉我当前工作区路径，确认后再执行。
先检查当前 Python 能否导入 numpy 和 matplotlib；如果任一模块不可导入，停止并报告缺少什么，不要安装任何依赖。
只在我的个人临时学习目录中创建 study_minutes.py。
在脚本内写入 5 天学习时长数组：[25, 40, 30, 50, 35]，单位为分钟。
使用 numpy 计算总时长、平均值、最大值和最小值，并在终端以中文标签输出。
使用 matplotlib 生成 5 根柱状图，横轴使用 Day 1 到 Day 5，纵轴使用 Minutes；保存为同目录 study_minutes.png。
只修改这两个新文件，不读取 samples/，不访问网络，不安装依赖，也不修改其他文件。
运行脚本后报告终端输出和 PNG 的完整路径。
```

这份提示词给出了输入数据、输出位置、允许的库、禁止的动作和可观察的验收标准。对初学者而言，第一轮不必理解 NPU 或案例工程；关键是看见数组如何进入计算，数值如何变成一张图。

#### 参考实现

Agent 生成的版本可能不同。一个满足最小要求的脚本如下：

```python
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

minutes = np.array([25, 40, 30, 50, 35])
days = np.arange(1, len(minutes) + 1)

print("总时长:", int(minutes.sum()), "分钟")
print("平均时长:", float(minutes.mean()), "分钟")
print("最大时长:", int(minutes.max()), "分钟")
print("最小时长:", int(minutes.min()), "分钟")

plt.bar(days, minutes)
plt.xlabel("Day")
plt.ylabel("Minutes")
plt.xticks(days)
plt.tight_layout()
plt.savefig(Path(__file__).with_name("study_minutes.png"), dpi=160)
```

这里的 `minutes` 是输入，`numpy` 负责数组计算，`matplotlib` 负责把同一组数字画成图。图中使用英文轴标签，避免初次运行时因中文字体缺失造成无关报错；终端输出仍使用中文标签。

#### 预期结果

使用上面的数组时，终端应包含：

```text
总时长: 180 分钟
平均时长: 36.0 分钟
最大时长: 50 分钟
最小时长: 25 分钟
```

目录中还应出现 `study_minutes.png`，图中应有 5 根高度分别为 25、40、30、50、35 的柱子。数值或柱子不一致时，不要立刻让 Agent 重写全部代码；先让它说明数组、求和和绘图各在哪一行。

控制机上的一次实际运行得到下图。控制机为 Intel CPU 的开发机；这张图证明本机 Python 环境完成了数组计算和绘图，不表示 310B 或 NPU 已经通过。

![Intel 控制机生成的五天学习时长柱状图](./img4/study-minutes-local-intel.png)

*图4　Intel 控制机生成的五天学习时长柱状图*

- 控制机使用 Anaconda、NumPy 与 Matplotlib 完成了本次普通 Python 计算和绘图。
- 图中五根柱子从左到右对应 25、40、30、50、35 分钟；数值与终端统计一致。

#### 第二轮：只增加一个图形元素

确认第一轮的数字和图片正确后，再提出**一个**可验证的修改：

```text
不要修改 minutes 数组、文件位置或依赖。请在 study_minutes.png 中增加一条表示平均值的虚线，
并添加图例。运行后说明你增加了哪两行绘图逻辑，以及新的平均线应位于哪个数值。
```

第一轮先验证“计算和出图”，第二轮只验证“一处修改是否准确”。将修改限制在一个问题上，学生才能看见 Agent 的变更是否真正对应了自己的要求。

#### 验收步骤

完成后按下面顺序验收：

1. 检查计划：只创建个人临时学习目录中的 `study_minutes.py` 与 `study_minutes.png`，没有读取 case 或修改其他文件。
2. 检查环境：若 `numpy` 或 `matplotlib` 不可导入，Agent 是否停止并报告，而不是擅自安装。
3. 检查数值：总时长为 180，平均值为 36.0，最大值为 50，最小值为 25。
4. 检查图片：`study_minutes.png` 存在且有 5 根柱子；横轴是 Day 1 到 Day 5。
5. 检查修改：第二轮只增加平均值虚线和图例，平均线位于 36.0。
6. 用一句话记录：输入数组是什么、`numpy` 计算了什么、图片如何证明结果生效。

### 第二个例子：用调试插件在 310B 上复现图表 {#src-appendix-appendix4-debug-plugin-example}

第一个例子在开发机上建立了“输入数组 -> 数值 -> 图片”的关系。接下来把**同一个脚本**交给已经配置好的 310B 开发板运行，学习调试插件怎样把目标板、运行环境、命令和输出连在一起。

本例只做 NumPy 和 Matplotlib 的普通 Python 计算，不调用 NPU、ACL、ATC 或模型推理。课程板卡的 Anaconda `base` 环境可直接用于这类非 NPU 小练习，因此这里显式使用 `environment: "base"`。这不是案例运行环境的替代方案：正式案例仍使用统一的 `ascend` 环境，不能因为这个例子能在 `base` 中运行，就把 NPU 程序迁回 `base`。

在 DSH 中输入。把 `<当前板>` 替换为左侧开发板记录中实际选择的设备：

```text
先使用 ascend_probe 对 <当前板> 做只读探测，告诉我实际 SoC、当前 SSH 状态和 base 环境是否可作为普通 Python 计算环境。
不要运行 NPU 推理，也不要安装任何依赖。

然后为同一组数据 [25, 40, 30, 50, 35] 准备一个板端任务：
- 只在教师指定的临时练习目录中创建 study_minutes_board.py 和 study_minutes_board.png；
- 使用 environment: "base"；
- 先检查 numpy 和 matplotlib 能否导入；不可导入时停止并报告；
- 用 numpy 输出总时长、平均值、最大值、最小值；
- 用 matplotlib 的 Agg 后端保存柱状图；
- 先调用 ascend_board_run dryRun: true，展示将执行的命令、工作目录和输出文件名；
- 等我确认后，才使用 allowStateChange: true 实际运行。
```

这里的 `dryRun` 不是模拟结果，而是让学生先核对目标板、`base` 环境、工作目录和写入范围。确认后实际运行时，应保留以下证据：

**表4　板端实验的证据与结论范围**

| 证据 | 应回答的问题 | 不应扩大为 |
| --- | --- | --- |
| `ascend_probe` 的 SoC/SSH 输出 | 这次操作对应哪块板，SSH 是否可达 | CANN、PyACL 或模型推理已经通过 |
| `base` 中的导入检查 | 该板的普通 Python 环境能否导入两个库 | 统一案例 `ascend` 环境已经验收 |
| `ascend_board_run` 的退出码、四个统计量和 PNG 路径 | 同一数组是否在板端完成计算和出图 | NPU 性能、数值精度或业务质量已经通过 |

#### 本次 8T 板端实测

下面是本附录这组数组在一块 8T 310B 开发板上的实际记录。它是一次普通 Python 绘图的 **observed-pass**，不应与 NPU 模型验收混写。

**表5　8T板端图表复现实测**

| 项目 | 实际结果 |
| --- | --- |
| 目标板 | 8T 310B 开发板；SSH 探测完成 |
| Python 环境 | Anaconda `base`；NumPy 与 Matplotlib 均可导入 |
| 运行结果 | 退出码 0；总时长 180，平均值 36.0，最大值 50，最小值 25 |
| 图片证据 | 成功生成柱状图，五根柱子从左到右对应 25、40、30、50、35 分钟 |

下图是该板端运行的可见结果。它与控制机图的柱子高度一致，说明同一输入数组在两套普通 Python 环境中得到同一统计和图形；它们仍应作为两次独立运行分别记录，不能只凭视觉相同把文件当成同一产物。

![8T 310B base 环境生成的五天学习时长柱状图](./img4/study-minutes-board-8t.png)

*图5　8T 310B base 环境生成的五天学习时长柱状图*

第一次 dry-run 暴露了临时工作目录尚未创建的问题，真实执行在由脚本创建专属目录后通过。这说明 dry-run 应同时核对命令和工作目录；临时输出目录不能只写在脚本正文中而忽略任务启动目录。

本次 `npu-smi` 同时报告 `Health Alarm`、温度约 79–81 ℃。这些是需要保留的设备诊断事实，但没有单独阻断本例，因为这里没有执行 NPU 推理；若后续运行 ACL、模型或性能任务，仍应从具体失败信号而不是单凭 Alarm 判断。

若板端运行失败，先报告失败发生在环境激活、库导入、文件写入还是绘图阶段，再决定下一步；不要让 Agent 自动安装软件包或把失败归因于 310B 的 NPU。

### 第三个例子：用写作插件审计同一练习 {#src-appendix-appendix4-writing-plugin-example}

第二个例子产生了数字、图片和一段可解释的结论。下一步不是直接改正式教材，而是先把结果写成一份小型实验记录。写作插件的 `ascend310b_writing_record_audit` 专门审指定的临时 Markdown 记录：它检查标题层级、代码块语言、相对图片与链接、中文标点、编码和行尾，但不把正式教材的冻结标题、sidebar 或锚点要求强加给学生草稿。

先让 Agent 在与图表同一临时学习目录中创建 `study_minutes_record.md`，记录至少包括：输入数组、控制机环境与结果、8T 的环境/结果、两张图片和“本例不是 NPU 推理”的边界。然后在已启用写作工具的DSH或ChatGPT/Codex会话中输入以下请求。

```text
不要修改任何文件。运行 ascend310b_writing_record_audit：
- root 指向当前教材仓库；
- file 使用刚创建的临时学习记录相对路径。

解释这份记录是否存在：
1. 标题层级跳跃、手写编号或没有语言标记的代码块；
2. 不能解析的相对图片或链接；
3. 中文半角标点、行尾空白、CRLF 或末尾缺换行；
4. 路径逃逸或不在临时学习工作区下的文件访问。
只报告这份学习记录的发现；不要修改记录，也不要运行全书审计。
```

本工具只允许仓库指定临时工作区下的相对 Markdown 路径，并拒绝绝对路径、`..` 和指向仓库外的符号链接。这样学生可以实际使用写作插件养成记录习惯，又不会让 Agent 读取任意本机文档。

#### 本次学习记录审计结果

本次对一份包含两张已存在图、输入数组、控制机与 8T 环境/结果以及 NPU 边界说明的学习记录运行 `ascend310b_writing_record_audit`：扫描 1 个记录文件，结果为 0 个 error、0 个 warning、0 个提示。没有出现标题层级、链接、图片、编码或 Markdown 卫生问题。

当学生准备把记录迁入正式教材时，再使用 `ascend310b_writing_audit scope=appendix` 审计 `src/` 中的正文，并补做本地网页预览。分区审计检查该分区的稿件。站点配置和跨目录问题还要通过 `scope=all` 复核。

这个例子把同一张统计图从“能跑”推进到“记录能审”。学生应理解三类证据的区别：`numpy` 和 `matplotlib` 的输出证明计算与绘图发生；调试插件证明哪块板和哪个环境执行了任务；学习记录审计证明临时 Markdown 的结构、路径和卫生合格。三者都通过，仍不等于 NPU 推理、模型精度或案例交付已经通过。

## 调试插件功能详解 {#src-appendix-appendix4-debug-plugin-detail}

前三个练习只使用了少量调试工具。本部分作为插件参考手册，第一次阅读可以先浏览能力分组和工作台，遇到板端问题时再按需查阅。CPU频率测量放在本节末尾，作为独立可选实验，不进入默认探测。

调试插件不是“自动修好开发板”的按钮。它把问题拆成设备身份、传输、环境、转换、加载、服务、外设和性能等层；每一层只回答一个可以验证的问题。工具返回的结论必须和本次板端输出对应，不能把SSH可达、探测成功、外设枚举成功或一次推理成功互相替代。

### 选择昇腾310B调试插件 {#src-appendix-appendix4-debug-skills}

假设同学发来一段报错，想知道案例 4 为什么加载失败。手上只有日志时，先在 ChatGPT/Codex 中离线检查。需要重新采集图像、执行模型或部署服务时，使用前文安装的 DSH 插件。两端各有 15 个同名技能，技能告诉 Agent 应该检查什么，宿主提供的工具决定它能执行哪些操作。

如果前面已经装好两个插件，直接开始离线练习。只需要调试功能时，在能操作本地仓库的 ChatGPT 桌面端或 Codex 中说一句话。

> 请从当前课程仓库安装并启用昇腾310B调试插件，用一段模拟的 310B4 日志做离线自检，告诉我识别出的型号和缺失信息，不要连接开发板。

离线练习无需 SSH。首次在线探测时，告诉助手目标板的主机名或地址、端口和本机已有的 SSH 登录方式，让它按插件示例配置目标。多板时明确指定本次使用哪一块。密码和私钥只留在本机。

技能名以 `ascend310b-` 开头。例如，核对环境时选择 `ascend310b-env-check`。下表只列出前缀后的部分。

| 要回答的问题 | 技能名后半部分 |
| --- | --- |
| 故障在哪一层，环境与芯片是否匹配 | `debug`、`env-check`、`npu-arch` |
| 程序和算子实现是否正确 | `cann-development`、`code-review`、`api-best-practices`、`sync-audit` |
| 调用为何报错、崩溃或卡住 | `runtime-debug`、`crash-debug` |
| 采集和播放是否有实际证据 | `camera-debug`、`microphone-debug`、`speaker-debug` |
| 如何复现案例、比较输出或解释耗时 | `case-testing`、`precision-debug`、`msprof` |

### 用一段日志练习判断证据

ChatGPT/Codex 版提供五个只读工具。用 `ascend_probe` 采集或解析记录，用 `ascend_check` 判断证据是否齐全，用 `ascend_debug_plan` 生成排查计划，用 `ascend_sample_index` 查找案例 1 至 9 的入口。只有需要补采板端信息时，才用 `ascend_board_exec` 执行白名单中的单条诊断命令。

将以下提示词和模拟记录一起提交。这里的设备行只是练习输入。

```text
使用 ascend310b-env-check。把下列记录作为 rawText 传给 ascend_check，
指定 case 为 case4。仅离线分析，不连接开发板。列出已知事实和缺失项。
===ABS_BEGIN:npu_smi_info===
| NPU Name | Health | Power(W) |
| 0 310B4 | Alarm | 12.8 |
===ABS_END:npu_smi_info===
```

预期识别到 310B4，映射到 8T，保留 Alarm。记录里缺少 CANN、驱动和 ACL 导入结果，所以结论为 `incomplete`。如果换成 310B1，应单独记录为 20T。明确识别到范围外的芯片时返回 `out-of-scope`。在范围内实测导入失败才有对应的 `observed-fail` 证据。即使环境通过，模型推理仍为 `untested`。

两端的 `ascend_check` 省略 `case` 时检查核心依赖，传 `case1` 至 `case9` 追加指定案例的依赖，传 `all` 检查全部登记依赖。核对 `ascend`、Python 3.9.25、`cpython-39-aarch64-linux-gnu`、启动后的 user-site 隔离、CANN 激活、PyACL、aclruntime 和实际导入结果。只读版不创建 MindSpore 设备上下文，检查案例 9 或全部依赖时需补充这一项板端记录。

下文的工作台、设备发现、外设采集和受控执行均以 DSH 版为例。

### 发现与身份 {#src-appendix-appendix4-debug-discovery-tools}

**表6　身份与设备发现工具**

| 工具 | 用途 | 主要结果 | 边界 |
| --- | --- | --- | --- |
| `ascend_discover` | 扫描当前私有IPv4网络，读取板端SoC和物理网口MAC，写入本机开发板记录 | 稳定逻辑板卡ID、MAC别名、IP、系统和软件变化 | 只扫描私有网段；开放22端口的任意主机不等于310B |
| `ascend_serial_probe` | 从COM/tty登录HwHiAiUser，读取hostname、IPv4、MAC和默认路由，再尝试SSH验证 | 串口阶段时间线、网络信息和可按需写入的设备记录 | 串口登录成功不等于SSH、CANN或NPU已经可用 |
| `ascend_serial_exec` | SSH不可用时执行一条白名单内的只读串口命令 | 单条板端输出 | 不接受任意shell、管道、重定向或写入命令 |

`ascend_discover`和串口发现都按物理网口MAC建立逻辑板卡身份，不按hostname或临时IP猜合并。8T与20T的结果分别保存；同一台机器上出现两个名称相同的板子，也不能仅凭机器名合并。

### 环境与版本 {#src-appendix-appendix4-debug-environment-tools}

**表7　环境与版本检查工具**

| 工具 | 用途 | 主要结果 | 边界 |
| --- | --- | --- | --- |
| `ascend_probe` | 读取SoC、NPU健康/温度/内存、OS、驱动、CANN、Python、PyACL、设备节点、内核模块和基础外设事实 | 带来源和证据等级的探测报告 | 当前非特权探测不提供可信固件版本；离线不等于硬件不支持 |
| `ascend_check` | 将实际SoC、驱动、CANN等组合与仓库记录和发布线比较 | `observed-match`、`documented-pairing`、`documented-unpaired`、`incomplete`等判定 | 版本配套通过不等于业务推理、精度或性能已经通过 |

探测结果中的`scope.applicable`表示芯片是否属于310B范围，`transport`表示传输是否完成，`missingCore`表示哪些关键事实尚未采集。缺少事实只能写`untested`，不能写成不支持。

### 分层调试与样例 {#src-appendix-appendix4-debug-plan-tools}

**表8　分层调试工具及样例**

| 工具 | 用途 | 主要结果 | 边界 |
| --- | --- | --- | --- |
| `ascend_debug_plan` | 根据错误文本、领域或`rawText`生成先设备、再CANN、再转换/加载/服务的分层计划 | 每步的检查动作、停止条件和下一步 | 计划不能替代当前层的实际输出 |
| `ascend_sample_index` | 按症状、模型、案例名或调试类型查找仓库样例 | 样例ID、README、入口命令、测试命令和依赖能力 | 索引命中不等于该样例已经在当前板通过 |
| `ascend_board_exec` | 执行一条白名单内的只读诊断命令 | stdout、stderr、退出码和等价调用 | 拒绝管道、链式命令、重定向、包安装和服务修改 |

### 受控执行与资产 {#src-appendix-appendix4-debug-execution-tools}

**表9　受控执行与资产检查工具**

| 工具 | 用途 | 主要结果 | 边界 |
| --- | --- | --- | --- |
| `ascend_board_run` | 在指定环境运行教程脚本、Python、pytest、ATC、msame或msprof | 退出码、耗时、stdout、stderr和完整命令 | 预演传 `dryRun: true`，无需授权。核对 target、cwd、环境和写入范围，获准后关闭预演并传 `allowStateChange: true` |
| `ascend_apt_install` | 在用户明确确认后安装允许的apt包 | 包列表、命令、退出码和日志 | 属于系统级变更，不能为了绕过一个缺失依赖自动执行 |
| `ascend_model_download` | 从华为云、Hugging Face镜像、GitHub代理或明确HTTP来源下载资产 | 下载来源、目标、大小和可校验摘要 | 模型或数据集不应直接复制进Git；固定版本和来源边界必须记录 |
| `ascend_ui_capture` | 用宿主机浏览器打开板端HTTP页面并保存PNG | 截图、视口、尺寸和文件摘要 | 截图只能证明页面可见，不能证明推理或业务质量通过 |

`ascend_board_run`默认激活统一`ascend`环境并设置`PYTHONNOUSERSITE=1`。`environment: "base"`只用于显式非NPU系统诊断；它不能成为正式案例环境失败后的静默回退。

### 板端目录与隔离环境 {#src-appendix-appendix4-board-workspace}

开发板的家目录同时保存SSH、Conda、桌面会话和缓存。把案例服务、模型和临时调试目录直接放在`/home/HwHiAiUser`下，短期看起来方便，长期会使Case4、Case9和不同Agent任务互相混杂，也无法判断一个目录是否可以删除。课程统一把项目数据放在`Documents`中的一个根目录：

```text
/home/HwHiAiUser/Documents/Ascend310/
├── deployments/
│   └── caseN/<tier>/<release-id>/
├── workspaces/
│   └── caseN/<task-id>/
├── assets/
│   └── caseN/{models,datasets}/
└── archives/
    └── caseN/<release-id-or-date>/
```

`deployments`只存放可以启动的发行版本。每次服务必须从精确的`<release-id>`目录启动，不能从用户家目录、DSH工作区或旧案例目录启动。`workspaces`只存放任务脚本、转换中间物和短期诊断输出；一个任务一个子目录，任务结束后先检查清单，再决定归档或清理。`assets`存放按来源、字节数和SHA-256核验过的模型与数据集，不能与模板、采集图、报告或源码混放。`archives`用于保留已经确认无运行服务占用的旧版本，迁移后仍要保留回滚窗口。

8T、20T和其他实际档位的部署目录必须分开。掌纹案例还要把可见光和红外摄像头的模板、校准、报告和任务质量证据分开保存；即使两个设备都显示为`/dev/video0`，也不代表它们可以共享模板或阈值。插件的短期外设证据只写到`/tmp/ascend310b-debug`，不能把这里当成模型目录或服务目录。

正式案例统一使用一个新建的、用户拥有的Conda环境`ascend`，Python固定为`3.9.25`。环境隔离的目标是让案例不依赖`base`或`~/.local`里碰巧存在的包。迁移时先记录旧环境和正在运行的服务；确认没有进程使用后，将旧环境重命名为带日期的`ascend-legacy-<date>`作为回滚材料，再创建新的`ascend`环境。不要为每个案例复制一个环境，也不要把CANN、驱动或固件复制到Conda环境中。

服务、测试和板端脚本必须在同一个shell中完成环境激活：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -c "import sys, cv2, acl; print(sys.executable); print(cv2.__version__); print(acl.__file__)"
```

这条导入检查只证明当前shell的Python、OpenCV和PyACL可用；它不证明模型已加载、摄像头已出帧或NPU推理正确。任何目录创建、下载、同步、归档或删除之前，先确认绝对路径位于`Documents/Ascend310`的对应层级。DSH任务的默认工作目录只能是`workspaces`；它不能因为省略`cwd`而回退到家目录。

### 部署前的目录核对 {#src-appendix-appendix4-deployment-boundary}

部署前按顺序完成以下核对：

1. 读取目标板的SoC、档位、CANN、驱动和`ascend`环境；8T、20T分别记录。
2. 列出旧案例目录、端口监听进程、模型、模板和报告。先归档或迁移已经确认不再运行的内容，不对`$HOME`、`Documents`或通配符路径执行递归删除。
3. 从GitHub固定commit获取源码，并将发行版本同步到`deployments/caseN/<tier>/<release-id>`。模型从固定Hugging Face revision取得，或明确标记为离线包；不能把控制器上未提交源码和模型复制后写成可复现发布。
4. 在新发行目录设置案例根路径，校验资产，再启动服务。启动后记录PID、工作目录、端口、健康接口、真实请求和摄像头释放结果。
5. 浏览器人工查看目标板页面。页面能打开只证明UI可达；模型加载、NPU推理、任务质量和性能仍要分别验收。

### 摄像头与音频 {#src-appendix-appendix4-debug-peripheral-tools}

**表10　摄像头和音频探测工具**

| 工具 | 用途 | 主要结果 | 边界 |
| --- | --- | --- | --- |
| `ascend_camera_capture` | 从V4L2节点读取真实帧 | 实际分辨率、FourCC、FPS、非空帧、JPEG和校验信息 | 列出`/dev/videoN`不等于该节点能采集 |
| `ascend_microphone_record` | 从ALSA或PulseAudio/PipeWire录音 | WAV、时长、RMS、峰值、零值和削波比例 | 声卡能枚举不等于麦克风能录到有效声音 |
| `ascend_speaker_test` | 通过当前输出设备播放固定正弦波 | 输出路由、WAV信息和执行结果 | 命令成功不等于用户实际听到声音 |
| `ascend_play_recording` | 回放插件固定目录中的录音 | 回放路由、文件信息和执行结果 | 回放成功仍需要人工确认听感 |

### 如何阅读一次探测 {#src-appendix-appendix4-debug-read-result}

一次探测的证据要分开阅读：

**表11　单次探测结果的判断范围**

| 证据 | 能证明 | 不能证明 |
| --- | --- | --- |
| SSH端口可达 | 本次网络和登录路径可达 | CANN、PyACL、外设或推理可用 |
| `scope.applicable=true` | 当前芯片属于310B范围 | 当前模型或业务已经适配 |
| `pairing`判定通过 | 该软件组合在仓库记录中有对应证据 | 本次新任务一定通过 |
| 外设枚举成功 | 系统看到了设备节点 | 设备能采集、录音或播放 |
| 单次推理或测试返回0 | 该次输入完成了一次路径 | 精度、性能和生产稳定性达标 |
| 串口partial | 已读到部分网络事实 | SSH身份已经建立 |

### 当前调试工作台 {#src-appendix-appendix4-debug-workbench}

打开“昇腾310B调试”后，右侧工作台包含七个页签。它们不是七套独立工具，而是围绕同一块逻辑开发板逐步补充证据：

**表12　调试工作台页签与用途**

| 页签 | 当前内容 | 什么时候使用 |
| --- | --- | --- |
| 概览 | SoC、档位、健康/温度、NPU 内存、CANN、驱动和分类更新时间 | 第一次判断这块板是谁、上次数据来自何时 |
| 摄像头 | 设备名称、`/dev/videoN`、能力、FourCC、分辨率、FPS 与单帧预览 | 设备插拔后更新摄像头信息；需要真实帧时再采集 |
| 音频接口 | ALSA、PulseAudio/PipeWire、蓝牙、麦克风录音、扬声器测试和录音回放 | 声卡能枚举不等于可录可放，应分别做实测 |
| 串口记录 | COM/tty、阶段时间线、SSH 验证结果和脱敏 transcript | SSH 找不到板、串口占用、登录超时或网络恢复失败时 |
| 开发板记录 | 逻辑板卡 ID、稳定 MAC 别名、IP、软件变化和显式绑定 | 多块同名板、DHCP 变化或历史记录需要分辨时 |
| 调试 | 症状、分层计划、匹配样例和案例依赖 | 已有错误文本，需要决定下一条最小检查时 |
| 原始输出 | 保存的 facts、版本组合与原始探测节选 | 需要核对模型结论是否真的由板端输出支持时 |

面板启动时读取最近一次保存的设备信息，**不会**自动执行完整探测。顶栏三个按钮也有不同含义：

- “检查在线”只检查 SSH 端口是否可达；绿色只表示本次 SSH 可达，不表示 CANN、PyACL、摄像头或推理已经通过；
- “串口发现”从本机 COM/tty 登录，读取网络信息并尝试恢复 SSH 定位；串口可达、SSH 可达和 NPU 可用是三个不同结论；
- “局域网扫描”只扫描当前私有网络范围，通过板端 MAC 和 SoC 确认身份，不把开放 22 端口的任意主机当成 310B。

配置目标的主机名和发现记录如果实际连到同一个`IP:port`，在线状态只计一个端点。两边MAC不一致时，面板标记“身份冲突”，要求用户在开发板记录中显式绑定，不能自动合并身份。

开发板按稳定物理网口 MAC 归档，不按 hostname 或临时 IP 归档。两块出厂主机名相同的板仍应是不同记录；同一块板换 DHCP 地址或切换有线/无线网络后，只有在观察到已知 MAC 别名时才归并。8T 与 20T 的环境、性能和精度证据必须分开保存。

### 从“在线”到“可解释结论” {#src-appendix-appendix4-debug-order}

遇到板端问题时，按下面顺序缩小范围。每一步只回答一个问题，避免一上来执行长时间整板探测：

1. 点击“检查在线”。若 SSH 不可达，先检查电源、网线或 SSID；不要将离线写成硬件不支持。
2. 没有已知地址时使用“串口发现”；没有串口时再使用“局域网扫描”。确认面板中的 MAC、IP 和逻辑板卡 ID 是否对应目标设备。
3. 进入概览，点击“更新系统信息”，再用 `ascend_check` 判断 SoC、驱动和 CANN 的证据状态。版本配套完整不等于业务推理已经通过。
4. 设备问题只更新相应类别：摄像头使用“更新摄像头信息”，音频使用“更新音频接口信息”。这样不会用旧外设数据伪装为刚刷新。
5. 需要硬件证据时再执行一次明确的外设动作：摄像头必须取得非空帧；麦克风必须生成非空 PCM；扬声器播放命令完成后仍需人工确认是否听到。
6. 有错误文本时转到调试页，或请求 `ascend_debug_plan`。先满足当前层的停止条件，再进入 ATC、OM 加载、服务、精度或性能层。
7. 需要执行下载、ATC、测试或脚本时，先使用 `dryRun` 检查目标与命令；只有确认写入范围后才传 `allowStateChange: true`。

### 用 msprof 查看推理慢在哪里 {#src-appendix-appendix4-msprof}

当程序能完成推理，但处理一张图比预期慢时，可以让Agent使用调试插件中的[ascend310b-msprof技能](https://github.com/zhouxzh/Ascend310/blob/ff30a87f4ed15409d33ef55bf9aa81dba3cc8ead/tools/dsh-plugin-ascend310b-debug/skills/ascend310b-msprof/SKILL.md)。`msprof`是CANN在板端运行的性能采集工具。它记录设备执行和ACL调用，让我们分清时间花在算子执行、数据复制，还是程序的其他步骤。

在DSH中打开课程仓库。若找不到该技能，请助手检查项目技能是否同步，保留本地修改并在同步后开启新会话。把下面提示词中的目标板、程序和模型换成自己的实验对象。

```text
使用 ascend310b-msprof 技能，分析 <目标板> 上 <已跑通的 OM 推理程序>。
先用 ascend_probe 核对 SoC、CANN、驱动和 ascend 环境，再检查 NPU 是否有其他负载。
使用固定合成输入，只采集一个模型，输出写入该案例的板端任务目录。
先用 ascend_board_run 的 dryRun 展示目标、环境、命令和写入目录。
我确认后再采集。请给出设备迭代耗时、数据复制耗时和主要算子，并附报告路径。
```

看到报告后，先核对设备、模型ID和实际迭代次数。用`step_trace`查看设备迭代耗时，用`api_statistic`查看模型执行和数据复制，再从`op_statistic`找耗时较多的算子。读取报告时留意时间单位，例如微秒需除以1000才是毫秒。

智能考勤机的一次板端采集中，20T板的检测模型设备迭代用时较短，但数据复制用时较长。要解释浏览器里一次打卡要等多久，还需在未开启采集的情况下另测预处理、解码和请求的完整路径。可对照[第2章的msprof示例](../book/chapter2.md)复习计时口径。

### 用“串口记录”定位连接失败 {#src-appendix-appendix4-serial-records}

开发板没有出现在 SSH 列表中时，不要反复猜 IP。先运行“串口发现”，再打开“串口记录”。每条记录列出会话时间、COM/tty、结论、耗时、hostname、IP、MAC 和阶段时间线；详情页保存已经脱敏的串口文本。

记录停在不同位置，表示故障层次不同：

- “打开端口”失败，通常是 PuTTY、串口监视器等程序占用了 COM，或当前用户没有权限；
- “等待登录提示”“登录认证”或“确认用户身份”失败，应检查串口线、115200 8N1、端口选择和 `HwHiAiUser` 凭据；
- “读取网络信息”完成而“验证 SSH”失败，说明串口链路正常，仍需检查网段、22 端口、`sshd` 和公钥认证；
- 会话显示“已取消”，只说明本机取消了辅助进程，不等于开发板故障；
- 会话显示 partial，通常表示串口已取得设备信息，但 SSH 身份验证尚未形成可执行 target。

记录默认只保存在 DSH 本机数据目录中。密码、token、key、私钥文本和终端控制字符会被替换；hostname、IP、MAC、COM 口仍属于设备环境信息。单条 transcript 最多保留 64 KiB；默认最多 50 条、30 天、合计 20 MiB。清理记录只删除本机诊断历史，不会修改串口、网络或开发板。不要把完整记录提交到 GitHub 或直接粘贴到公开问题单。

### 给 Agent 的调试提示词 {#src-appendix-appendix4-debug-prompts}

Vibe Coding 不应把“帮我修好开发板”交给 Agent 直接执行。提示词要限定目标、证据、动作和停止条件。例如：

```text
只检查当前选择的昇腾 310B 是否 SSH 在线，不执行完整探测，也不要修改开发板。
如果离线，说明下一步应使用串口发现还是局域网扫描。
```

```text
读取最新一条串口记录。告诉我它停在打开端口、登录、身份确认、网络信息还是 SSH 验证；
只引用脱敏 transcript 中必要的几行，不要清理任何记录，也不要执行写入操作。
```

```text
更新当前板的摄像头信息，列出每个可采集节点的设备名、FourCC、分辨率和 FPS。
不要采集图像；如果需要实测帧，先说明将写入哪个固定目录并等待确认。
```

写作插件产出“可交付的教材”，调试插件产出“可复核的板端证据”，两者共用同一个仓库，但**证据边界不同**：教材通过审计不等于板端跑通，板端跑通也不等于教材写对。

### 可选实验：测量CPU运行频率 {#src-appendix-appendix4-cpu-frequency-method}

CPU频率**不属于**默认探测。插件当前读取NPU健康、温度、NPU内存和系统版本，但不会在每次`ascend_probe`中读取CPU频率，也不会自动运行CPU压力测试。

课程使用的8T和20T镜像存在以下限制：

- `/sys/devices/system/cpu/cpufreq`没有注册常规CPU调频策略，不能直接读取`scaling_cur_freq`或`scaling_max_freq`；
- `npu-smi info -t cpu-freq-up -i 0 -c 0`接口存在，但两块板都返回不支持；
- `/proc/cpuinfo`只有`BogoMIPS`，没有`CPU MHz`；`BogoMIPS`是延时循环校准值，不能换算成CPU频率；
- 普通用户读取`/sys/kernel/debug/clk/clk_summary`被拒绝，使用sudo读取后也只看到`refclk=150MHz`，没有CPU核心时钟；
- 普通用户的ARM PMU周期计数被拒绝，只有显式sudo测量才能取得核心周期。

需要比较香橙派AI Pro超频版和公版时，可以使用**短时PMU周期测量**：

1. 将当前线程固定到一个CPU核心；
2. 通过`perf_event_open`打开CPU周期计数器；
3. 让该核心执行固定时长的CPU密集循环；
4. 用CPU周期增量除以单调时钟时间增量，得到MHz估算值；
5. 对每个核心重复测量，并记录CPU温度、重复次数和是否发生降频。

可以概括为：

```text
CPU频率估算值 = CPU周期增量 / 单调时间增量
```

在课程的一块20T板上，以CPU0、300ms满载、单次测量的方式观察到约1595.2MHz。这是`observed`样本，只能说明该板在该次负载下的运行频率；8T尚未执行同样的测量，应标记为`untested`。单次结果不能直接判成超频。

超频比较必须固定板型、CPU型号、OS、内核、固件、散热、负载程序、核心、时长和重复次数。至少重复3次，报告中位数、最大值和温度，并把8T与20T结果分开。

这项实验需要显式sudo和明确的CPU负载确认，不应为此启用root SSH账户，也不应将它放进面板启动时的自动探测。完整的周期计数代码、失败处理和工程边界记录在调试插件的`docs/cpu-frequency-measurement.md`中。

## 验证清单 {#src-appendix-appendix4-validation}

- [ ] 能说出 Vibe Coding 的完整循环。
- [ ] 能区分 Agent、大模型、工具和工作区。
- [ ] `python --version` 和 `conda --version` 已确认可用。
- [ ] DSH 桌面版已安装并能从开始菜单启动，`设置中的“关于”` 能看到版本号。
- [ ] 没有使用 `npx`、`npm` 或 `pnpm` 安装 DSH。
- [ ] 已配置 API Key 和本仓库工作区。
- [ ] 写作练习已启用所选平台的写作插件。能区分 ChatGPT/Codex 只读诊断与 DSH 受控执行，能解释离线练习为何返回 `incomplete`。
- [ ] 能打开调试面板的“串口记录”，识别会话时间、COM 口、结论、阶段和脱敏文本。
- [ ] 能区分 COM 占用、登录超时和“串口成功但 SSH 失败”，不把串口记录写成 NPU 通过证据。
- [ ] 能说出调试插件的发现与身份、环境与版本、分层调试、受控执行、摄像头与音频五类能力。
- [ ] 能区分`ascend_board_exec`只读命令和`ascend_board_run`受控执行，不把`dryRun`当成真实运行结果。
- [ ] 能用`ascend310b-msprof`为已跑通的OM采集短时报告，并区分设备迭代、ACL复制和程序耗时。
- [ ] 能说明CPU频率不属于默认探测；BogoMIPS不是CPU频率，超频比较需要同条件满载测量。
- [ ] 能在所选工作区调用 `ascend310b_writing_audit`，从附录分区结果中找到本页的检查记录。
- [ ] 能区分插件安装、技能同步和工具执行，并根据任务选择教材或工程文档技能。
- [ ] 使用DSH项目副本时，能让助手核对同步状态并说明差异。
- [ ] 能背出 5 条安全规则。
- [ ] 第一次任务只创建个人临时学习目录中的 `study_minutes.py` 与 `study_minutes.png`，没有读取 case、模型或数据集。
- [ ] 能解释输入数组、`numpy` 统计量和 `matplotlib` 柱状图之间的关系。
- [ ] 终端数值为 180/36.0/50/25，图片中有 5 根对应的柱子和 36.0 的平均值虚线。
- [ ] 通过 `ascend_probe` 确认了第二例实际使用的 310B target，并先通过 `ascend_board_run` 的 `dryRun` 核对板端 `base` 环境、cwd 和写入范围。
- [ ] 能说明此处 `base` 只用于非 NPU 的 Python 绘图练习，正式案例仍使用 `ascend` 环境。
- [ ] 能运行 `ascend310b_writing_record_audit` 审计个人临时学习记录，并解释它与正式 `ascend310b_writing_audit scope=appendix` 的职责差异。

## 常见错误与坑 {#src-appendix-appendix4-pitfalls}

**表13　编程工具使用中的常见问题**

| 现象 | 可能原因 | 处理方式 |
|---|---|---|
| 还在跟着旧教程用 `npx` 安装 | 教程版本过旧 | 停止安装，改用课程提供的 DSH 桌面版安装包 |
| 桌面版装完却找不到命令 | 把桌面版当成 CLI 使用 | 从开始菜单启动图形界面，不需要终端命令 |
| 插件工具没有出现 | 插件未启用或工作区路径不符 | 核对插件状态和仓库路径，新建会话后重试只读审计 |
| Skill 没有生效 | 会话未刷新或技能副本过旧 | Codex核对已安装版本，DSH请助手核对项目技能后按需同步 |
| 串口发现提示 COM 被占用 | PuTTY、串口监视器或另一个程序仍打开该端口 | 关闭占用程序，在“串口记录”中确认失败阶段为打开端口，再重试 |
| 串口登录超时 | 端口、波特率、线缆、登录提示或凭据不正确 | 核对 115200 8N1 和 HwHiAiUser；优先显式选择已确认的 COM 口，不连续试未知端口 |
| 串口已读到 IP，但 SSH 仍失败 | 地址不在当前网段、22 端口不可达、`sshd` 或公钥认证未就绪 | 使用记录中的 IP/MAC 核对网络与 SSH；不要把串口成功当成 SSH、CANN 或 NPU 通过 |
| 把`BogoMIPS`当作CPU频率 | `/proc/cpuinfo`不提供当前CPU频率，`BogoMIPS`只是延时循环校准值 | 标记CPU频率未暴露；需要比较超频时再做显式PMU满载测量 |
| 希望每次探测都自动跑CPU满载测试 | CPU测量会影响系统负载和温度，不属于被动环境采集 | 保持默认探测只读；需要时单独确认并测量，记录温度、重复次数和核心 |
| DSH 找不到文件 | 工作区不在本仓库 | 先问当前工作区路径，再重新选择 |
| DSH 修改了原文件 | 文件边界不清晰 | 明确只读路径，检查计划后再批准 |
| `numpy` 或 `matplotlib` 导入失败 | 当前 Python 环境没有该库，或选错了解释器 | 停止并报告模块名与解释器路径；不要让 Agent 自动安装，先由教师确认环境 |
| 数值正确但没有 PNG | 缺少 `savefig`、输出路径不对，或脚本未运行到绘图语句 | 让 Agent 指出保存图片的那一行，确认 `study_minutes.png` 与脚本同目录 |
| 图中中文显示成方块 | 系统没有对应中文字体 | 首例保持 Day/Minutes 英文轴标签；不要为了画图安装字体 |
| Agent 一开始就读取 case 或安装依赖 | 提示词没有限制首例范围 | 重申只使用脚本内置数组；不读取 `samples/`，不安装依赖，不访问网络 |
| 代码能运行但讲不清 | 直接接受了生成结果 | 让 DSH 逐行解释，自己复述后再保存 |
| API Key 出现在代码中 | 配置时把 Key 当数据传给了 Agent | 删除 Key 并重新生成，绝不提交 |
| 数字与图形不一致 | 修改数组后没有重新运行，或绘图使用了另一变量 | 先比对 `minutes` 数组、终端输出和 5 根柱子的高度，再只修对应一处 |
| DSH 页面打不开 | 启动命令还在运行，或端口被占用 | 等显示 `URL: http://127.0.0.1:3080` 后再刷新 |

## 作业 {#src-appendix-appendix4-assignment}

1. 用自己的话写 300 字以内的“Vibe Coding 安全说明”，至少包含：Vibe Coding 是什么、5 条安全规则、3 个绝对不执行的操作、为什么每条结论都要自己验证。保存到个人临时学习目录。
2. 写一份 150 字以内的“提示词设计说明”，解释为什么提示词要包含目标、路径、输出位置和约束。保存到个人临时学习目录。
3. 让 DSH 在个人临时学习目录的 `study_minutes.py` 中把第 6 天的学习时长 45 分钟加入数组。先说明新的总时长 225 分钟和平均值 37.5 分钟，再修改并运行。
4. 让 DSH 只增加一条表示平均值的虚线和图例；检查图片中的平均线是否位于新平均值，不修改数组以外的计算规则。
5. 使用调试插件对一块已配置的 310B 先做 `ascend_probe`，再对同一学习时长数组运行 `ascend_board_run` 的 `dryRun`。在记录中写明 target、`environment: "base"`、cwd、预期输出和为什么这不是 NPU 推理验收。
6. 在同一个人临时学习目录写一份 `study_minutes_record.md`，包含输入、控制机结果、8T 结果、两张图片和 NPU 边界；用 `ascend310b_writing_record_audit` 审计它，修正所有 error 后保留审计摘要。
7. 解释 `ascend310b_writing_record_audit` 与 `ascend310b_writing_audit scope=appendix` 分别审什么文件、为什么不能混用。
8. 把 DSH 生成的代码逐行审查一遍，指出哪一段定义输入数组、哪一段计算统计量、哪一段保存图片，以及哪一种修改可能让数值和图形不一致。
9. 给出三个场景：“SSH不可达”“SSH可达但`import acl`失败”“摄像头节点存在但取不到帧”，分别选择调试插件中的工具，并写出第一个停止条件。
10. 用自己的话说明为什么CPU频率测量不能放进每次环境探测，以及比较超频版和公版时必须固定哪些条件。

## 评分要点 {#src-appendix-appendix4-grading}

**表14　练习成果评分要点**

| 项目 | 要求 |
|---|---|
| 认知 | 能解释 Vibe Coding 和 Agent 的基本概念 |
| 安全 | 能背出红线，看不懂的命令会停下来解释 |
| 提示词 | 提示词包含目标、路径、输出位置、约束和验收标准 |
| 代码审查 | 能逐行解释生成脚本，能指出风险和修改点 |
| 板端边界 | 能说明 target、SSH、`base` 绘图、`ascend` 案例环境和 NPU 推理分别证明什么 |
| 插件能力 | 能按问题选择发现、环境、分层调试、受控执行或外设工具，并说明返回证据不能证明什么 |
| 结果验证 | 终端统计量与数组一致，PNG 存在，柱子高度与平均值线都能解释 |
| 写作审计 | 能用记录审计检查自己的 `tmp` 实验记录，并解释它与正式附录审计的区别 |
| AI 协作 | 保留 DSH 修改代码的记录，并说明每处修改为什么安全 |

## 参考资料 {#src-appendix-appendix4-references}

- [datawhalechina/easy-vibe](https://github.com/datawhalechina/easy-vibe)：从零开始学 AI 编程，用“先看示例 + 自己动手做”组织课程。
- [datawhalechina/vibe-vibe](https://github.com/datawhalechina/vibe-vibe)：系统化的 Vibe Coding 教程，强调从“写代码”转向“对话式创作”。
- [Hannibal046/Awesome-LLM](https://github.com/Hannibal046/Awesome-LLM)：持续更新的大语言模型论文、工具和教程清单。
- [WangRongsheng/awesome-LLM-resources](https://github.com/WangRongsheng/awesome-LLM-resources)：中文友好的 LLM、Agent、多模态与训练推理资料汇总。
- [luban-agi/Awesome-AIGC-Tutorials](https://github.com/luban-agi/Awesome-AIGC-Tutorials)：面向入门学习的 LLM 和 AIGC 教程合集。
- [e2b-dev/awesome-ai-agents](https://github.com/e2b-dev/awesome-ai-agents)：AI Agent 框架、论文、工具和项目清单。
- [luo-junyu/Awesome-Agent-Papers](https://github.com/luo-junyu/Awesome-Agent-Papers)：以论文为主的 LLM Agent 综述和进展。
- [Shubhamsaboo/awesome-llm-apps](https://github.com/Shubhamsaboo/awesome-llm-apps)：Agent、RAG 和应用案例合集。
- [DSH 官方仓库](https://github.com/deepseek-ai/deepseek-harness)
- [DeepSeek 开放平台](https://platform.deepseek.com/)
