---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "附录 4：Vibe Coding 基础"
---

<!-- _class: cover -->

# 附录 4：Vibe Coding 基础

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 用DSH和ChatGPT编写、运行和验证程序

对应教材：`src/appendix/appendix4.md`

<!--
授课提示：从一张图能否证明程序正确开始。
-->

---

## 从自动补全到对话式编程

想知道哪几天学得比平常久，却想不起绘图函数的名字，怎么办？

- 自动补全从已经写出的几行代码接着写。
- 对话助手可以根据问题给出完整程序。
- 智能体还可以调用工具，运行程序并读取结果。

2025年2月，Andrej Karpathy用Vibe Coding描述了通过对话尝试小项目的做法。

<div class="source">[Karpathy 原文摘录](https://simonwillison.net/2025/Feb/6/andrej-karpathy/)</div>

<!--
授课提示：请学生先说出想看到的结果，再讨论程序如何生成。
-->

---

## 代码写得快，项目就做得快吗？

假设两次都要完成一张可以核对的图。

| 做法 | 写程序 | 排查环境 | 核对结果 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| 自己写 | 30分钟 | 0分钟 | 10分钟 | 40分钟 |
| 助手写 | 5分钟 | 25分钟 | 10分钟 | 40分钟 |

如果时间花在找解释器上，下次先核对Python路径。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：这是一组假设数字。请学生说明还应记录哪些返工时间。
-->

---

## 哪些任务可以让助手多试几次？

先问两件事。结果容易核对吗？改错了容易恢复吗？

在副本上试三种配色，看看日期和柱子是否仍然对应。

要改动正在使用的开发板，先核对影响范围，保留可以恢复的版本。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix4.html">附录 4</a></div>

<!--
授课提示：比较同一项修改在两种环境中的后果。
-->

---

## 模型能看到哪些信息

- 文本和代码会被切成Token，占用有限的上下文窗口。
- 推理需要足够的信息。模型可能编出缺失的函数名或版本。
- 多模态模型可以读图，但截图未必包含实际执行的程序。

同一天没有学习记录，应该填零还是排除？先说清记录的含义，再算平均值。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：让学生给出缺课和漏记两种情形，讨论分母怎样变化。
-->

---

## 怎样看模型榜单

GPT、Claude、Gemini、DeepSeek、Qwen和GLM都是模型系列。比较前要写清版本。

| 评测 | 主要观察什么 |
| --- | --- |
| LiveCodeBench | 能否按题意生成或修复程序 |
| SWE-bench Verified | 能否修改已有项目并通过测试 |
| Terminal-Bench | 能否在终端环境中完成任务 |

<div class="source">[LiveCodeBench](https://livecodebench.github.io/) · [SWE-bench](https://www.swebench.com/verified.html) · [Terminal-Bench](https://www.tbench.ai/)</div>

<!--
授课提示：请学生解释为何三个分数不适合直接相加。
-->

---

## 同样的解决率，成本相同吗？

历史示例取自2026年2月17日的SWE-bench Verified，使用mini-SWE-agent 2.0.0。

| 模型 | 解决率 | 单题费用（美元） |
| --- | ---: | ---: |
| Claude Opus 4.5 | 76.8% | 0.75 |
| Gemini 3 Flash | 75.8% | 0.36 |
| MiniMax M2.5 | 75.8% | 0.07 |
| GLM-5 | 72.8% | 0.53 |
| GPT-5.2 | 72.8% | 0.47 |
| DeepSeek-V3.2 | 70.0% | 0.45 |

<div class="source">[SWE-bench 历史数据](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json)</div>

<!--
授课提示：用两行75.8% 的结果讨论成本。注意历史价格和训练数据重叠的影响。
-->

---

## 怎样选适合自己项目的模型

选三道已经知道答案的题，分别给候选模型做。

1. 让它解释一段Python程序。
2. 给出真实报错，观察它能否找到原因。
3. 给一张容易看错的图，让它解释坐标和单位。

固定输入、权限和时间，比较首次正确率、人工补充次数和花费。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：如果日志不全，能指出缺少的证据也是有价值的回答。
-->

---

<!-- _class: visual -->

## 智能体如何使用工具

![智能体如何使用工具](../appendix/img4/dsh-tool-review.png)

<div class="source">图片：`src/appendix/img4/dsh-tool-review.png`</div>

<!--
授课提示：指出返回计划的分支。助手看见文件存在，人还要看图里的数据是否正确。
-->

---

## 谁负责什么

- 模型根据问题和上下文提出下一步。
- 工具实际读取文件或运行程序，MCP可用于连接外部工具。
- AGENTS.md记录项目约定，Skill保存一类任务的做法。
- Plugin可以把相关技能和工具装在一起。

读摄像头的操作说明、取得设备权限、采集一帧是三个不同的步骤。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：安装了技能也仍需设备与工具才能取得实际图像。
-->

---

## 使用DSH打开项目

从下载页选择桌面版，打开设置中的“模型”，选择已有配置或填写自己的API Key。打开Ascend310文件夹，先问一句。

> 你现在打开的是哪个文件夹？能找到这本教材的附录4吗？先别改。

核对路径末尾是否为 `src/appendix/appendix4.md`。

<div class="source">[DeepSeek Harness](https://deepseek.com/harness/)</div>

<!--
授课提示：密钥只保存在本机。没有仓库时可以另建空目录练习。
-->

---

<!-- _class: visual -->

## DSH桌面版主界面

![DSH桌面版主界面](../appendix/img4/dsh-webui-main.png)

<div class="source">图片：`src/appendix/img4/dsh-webui-main.png`</div>

<!--
授课提示：指明工作区选择器、会话列表和输入框。展示一次文件读取记录。
-->

---

## 在DSH中提出第一个请求

> 我这五天分别学了25、40、30、50、35分钟。帮我算算一共多久，平均每天多久，最多和最少各是多少，再画张柱状图。

先看保存目录和解释器，再让助手运行。程序和图片放在一起。

预期结果为总时长180分钟，平均36分钟，最长50分钟，最短25分钟。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：不需要开发板。若缺少库，先核对解释器。
-->

---

## 找到决定结果的几行代码

节选自附录中的 `study_minutes.py`。

```python
minutes = np.array([25, 40, 30, 50, 35])
days = np.arange(1, len(minutes) + 1)
plt.bar(days, minutes)
plt.savefig(Path(__file__).with_name("study_minutes.png"))
```

- 如果记满七天，横轴会跟着变吗？
- 从另一个目录运行脚本，图片会保存在哪里？

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：这是程序节选。说明导入库和完整运行文件的要求。
-->

---

<!-- _class: visual -->

## 交换两天，统计量还对吗？

![交换两天，统计量还对吗？](../appendix/img4/study-minutes-local-intel.png)

<div class="source">图片：`src/appendix/img4/study-minutes-local-intel.png`</div>

<!--
授课提示：交换第二天和第五天，四个统计量不变。请学生用原始数据核对柱子顺序。
-->

---

## 用ChatGPT独立画一张图

登录ChatGPT，新建对话。在可选时记下使用的模型或自动选择方式。

> 周一到周五我分别学了25、40、30、50、35分钟。哪几天超过平均数？帮我画张图，超过的柱子换个颜色，平均数画成虚线。

如果只收到源码，先问有没有运行过。能下载图片时，保存一份用于比较。

<div class="source">[ChatGPT 数据分析](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt)</div>

<!--
授课提示：即使没做DSH练习，也可以从这组数字开始。
-->

---

<!-- _class: visual -->

## 第五天为什么没有换色？

![第五天为什么没有换色？](../appendix/img4/study-minutes-mean.png)

<div class="source">图片：`src/appendix/img4/study-minutes-mean.png`</div>

<!--
授课提示：本图来自教材参考程序。第五天为35分钟，平均值为36分钟。
-->

---

## 在原对话里追问

上传图和相关程序，或粘贴决定颜色的几行代码。

> 如果正好等于平均数，会不会也被标出来？能给一组一眼就看得出区别的数据吗？

试试20、30、40。平均值为30。只有第三根柱子应该换色。

检查判断条件写的是 `>` 还是 `>=`。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：原来的五天没有一天等于平均值，不能区分两种写法。
-->

---

## 用Codex修改本地程序

打开练习目录，先确认助手看到的文件路径。

> 下周我会记满七天。拿副本试一下这个程序，再把改过的地方给我看，别覆盖原图。

查看文件差异。若横轴已按数据个数生成，先增加一组输入试验。

<div class="source">[Codex 使用说明](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)</div>

<!--
授课提示：指出对话中的文件副本与本地工作区的区别。演示查看Git差异。
-->

---

## 怎样比较两种工作方式

给两边相同的任务、数据和权限，记录完成时间及人工干预次数。

| 输入 | 平均值 | 预期变化 |
| --- | ---: | --- |
| 25、40、30、50、35 | 36 | 第二、四天换色 |
| 25、40、30、50、40 | 37 | 第五天也换色 |
| 20、30、40 | 30 | 只有第三天换色 |

改变第五天后，平均线还停在36吗？

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：区分模型、工作区和工具权限。分别记录手工执行的时间。
-->

---

## 周末没记，平均每天学了多久？

五天共180分钟，周末空白。

> 周六我确实没学，周日忘记填了。你会把哪几天算进去？

请DSH和ChatGPT各自计算。先预测答案，再查程序中决定分母的几行。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix4.html">附录 4</a></div>

<!--
授课提示：先让学生猜一猜36、30、25.7各是怎样算出来的。
-->

---

## 三个答案，三种不同的假设

- 36分钟。只算了原来五天，漏掉周六的零。
- 30分钟。六天有记录，周日暂缺。
- 约25.7分钟。把未填写的周日也当成零。

再想一步，七天全是零和七天全部空白，结果一样吗？

<div class="source">教材：<a href="https://310b.cn/appendix/appendix4.html">附录 4</a></div>

<!--
授课提示：让学生给出能发现错误的另一组数据。
-->

---

## 有了AI，还要学什么？

- 理解变量，才能发现平均线被固定在36。
- 理解比较运算，才能设计“正好相等”的测试。
- 理解程序执行环境，才能解释同一份代码为何换台电脑就失败。

先预测结果，再读关键代码，最后设计一组能暴露错误的输入。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：让学生解释缺失数据为何不能随意填零。
-->

---

## 边缘计算还要验证什么？

开发板上的网页能打开，画面却一直不动。

1. 设备列表里能找到正确的摄像头吗？
2. 取到的是有效图像吗？连续两帧的时间戳变了吗？
3. 服务是否反复返回同一张缓存图片？
4. 是否有证据表明模型确实在NPU上运行？

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：本页是排查思路。课堂绘图没有验证板端设备。
-->

---

## 改进一次技能，什么时候能省下时间？

假设整理方法用去60分钟，每次能节省5分钟。到第12次才抵消投入。

固定模型与权限，换一组没见过的问题，从空白对话开始比较。

把人纠错、复验的时间和选错设备的次数一起记下来。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix4.html">附录 4</a></div>

<!--
授课提示：讨论速度更快却更常选错设备是否值得。
-->

---

## 下一步，怎样把排查经验变成技能？

摄像头重新插拔后编号变了。下次应该记住设备编号，还是记住查找设备的办法？

- 保存设备信息、失败现象和修复后的结果。
- 把查找步骤整理成Skill，把重复查询做成工具。
- 用编号变化、设备占用和空帧检查新版本。
- 比较耗时与误判次数，再决定是否推广。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：引出后续写作插件和调试插件。要求保留失败记录，软件升级后重新验证。
-->
