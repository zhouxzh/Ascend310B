---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "附录 4：Vibe Coding"
---

<!-- _class: cover -->

# 附录 4：Vibe Coding

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 昇腾310B写作技能与板端调试

对应教材：`src/appendix/appendix4.md`

<!--
授课提示：教材审校可以选用ChatGPT/Codex或DSH，板端练习使用DSH。
-->

---

<!-- _class: center -->

## 本讲目标与路线

- 选择ChatGPT/Codex或DSH，核对插件版本与工作区
- 分清插件（工具）与 Skill（操作规程）
- 用写作插件检查教材，用调试插件复核板端证据
- 留下可复现的命令、截图和失败边界

<div class="source">教材：`src/appendix/appendix4.md` §3</div>

<!--
授课提示：四个目标对应后面四组页面；提醒学生每一步都要有可检查的证据。
-->

---

<!-- _class: center -->

## 为什么统一用桌面版

| 方式 | 学生要准备 | 常见问题 |
| --- | --- | --- |
| **DSH 桌面版** | 一个安装包 | 几乎没有环境依赖 |
| `npx` / `npm` | Node、npm、代理、PATH | 命令找不到、版本冲突 |
| 源码运行 | Git、Node、pnpm | 步骤多，出错点分散 |

课堂只采用桌面版；旧教程里的 `npx` 命令直接跳过。

> 桌面版自带运行时；旧教程里的 npm、npx 安装方式不再适用于本课程。

<div class="source">教材：`src/appendix/appendix4.md` §3.1</div>

<!--
授课提示：这里要明确说"不要用 npx"，并解释这能消除大部分环境问题。
-->

---


<!-- _class: section -->

# 01

## 桌面版与工作区

---

<!-- _class: center -->

## 安装与首次启动

1. 运行课程提供的 Windows x64 安装包
2. 默认选项安装，从开始菜单启动
3. 打开 `设置 → 关于`，确认版本
4. 本教材验证版本：`0.2.1-rc.2`

> 安装包已包含运行环境；学生不需要再安装 Node.js、npm 或 pnpm。

<div class="source">教材：`src/appendix/appendix4.md` §3.2</div>

<!--
授课提示：让学生举手确认自己能打开"关于"页；版本不同不影响操作，但工具名以实际为准。
-->

---

<!-- _class: visual -->

## DSH 桌面版主界面

![DSH 桌面版主界面](../appendix/img4/dsh-webui-main.png)

<div class="source">图片：`src/appendix/img4/dsh-webui-main.png`</div>

<!--
授课提示：指出左侧工作区、底部输入框和设置入口；本页只认界面，不展开操作。
-->

---

## 模型与工作区

- 在 `设置 → 模型` 填入 DeepSeek API Key
- 工作区选择本仓库根目录：
  - Windows：`D:\Github\Ascend310`
  - 板端：`~/Documents/Ascend310`
- 新建会话后先问：

```text
请告诉我当前工作区路径，以及你加载了哪些 skill。
```

<div class="source">教材：`src/appendix/appendix4.md` §3.3</div>

<!--
授课提示：工作区选错是最高频的失败；让学生把这句话保存成自己的开场检查。
-->

---

<!-- _class: section -->

# 02

## 插件与 Skill

---

<!-- _class: center -->

## 在 ChatGPT 或 Codex 中一句话安装

在支持本地操作的桌面端打开课程仓库，发送下面这句话。

> 请从当前课程仓库安装并启用昇腾310B写作套件和昇腾310B调试插件，分别用附录 4 和一段模拟日志验证工具能用，不要连接开发板。

- 写作套件应返回附录检查结果。
- 调试插件应识别模拟日志里的设备型号，并指出缺失项。

<div class="source">[附录4的安装步骤](https://310b.cn/appendix/appendix4.html#src-appendix-appendix4-codex-install)</div>

<!--
授课提示：本节可只安装写作套件。遇到授权提示时核对来源，按桌面端提示刷新会话后继续验证。
-->

---

## 按读者任务选择昇腾310B技能

- 讲清概念与先修知识，用 `ascend310b-writing-theory`。
- 设计案例练习，用 `ascend310b-writing-case`。
- 核对启动步骤，用 `ascend310b-writing-docs`。
- 查函数参数与返回值，用 `ascend310b-code-docs`。

18个写作技能都以 `ascend310b-` 开头，仅用于本仓库或明确指定的昇腾310B任务。

<div class="source">[附录4的技能选择指南](https://310b.cn/appendix/appendix4.html#src-appendix-appendix4-skill-guide)</div>

<!--
授课提示：让学生解释同一段代码写入教材和运行手册时，读者分别需要什么信息。
-->

---

<!-- _class: center -->

## DSH中的插件与技能

![DSH 插件与 Skill 的协作关系](../appendix/img4/dsh-plugin-architecture.png)

<div class="source">图片：`src/appendix/img4/dsh-plugin-architecture.png`</div>

<!--
授课提示：先让学生看清"桌面版—Skill—写作套件/调试插件—仓库—产物"这条链，再进入分工表。
-->

---

<!-- _class: center -->

## 写作套件与调试插件如何分工

| 插件 | 管什么 | 典型工具 |
| --- | --- | --- |
| 写作套件 | 教材与工程文档是否准确 | `audit` / `render` / `push_check` |
| 调试插件 | 板端为什么不对 | `ascend_probe` / `ascend_debug_plan` |

> 写作套件检查文档与产物，调试插件读取板端事实；两类结论不能互相替代。

<div class="source">图片：`src/appendix/img4/dsh-plugin-architecture.png`；DSH写作工具源码：`dsh-writing-suite`；调试插件源码：`tools/dsh-plugin-ascend310b-debug`</div>

<!--
授课提示：强调两条产物流不同——写作插件产出可交付教材，调试插件产出可检查的板端记录。
-->

---

<!-- _class: center -->

## 写作插件能做什么

| 工具 | 检查内容 |
| --- | --- |
| `audit` | 命名、锚点、链接、图片、排版、PDF 章节表、网页产物 |
| `render` | 缺字形、未定义引用、版面溢出、产物过期 |
| `push_check` | 提交内链接、产物新鲜度、预览确认 |
| `style` | 营销腔、空话、元话语、对话残留 |

工具全名以 `ascend310b_writing_` 开头。文稿检查不能证明板端推理成功。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：现场跑一次 audit，让学生看到工具输出，而不是只听介绍。
-->

---

<!-- _class: center -->

## 如何选择昇腾310B调试技能

两端各有 15 个同名技能，先根据手里的证据选择入口。

| 任务 | 技能 |
| --- | --- |
| 不确定故障在哪一层 | `ascend310b-debug` |
| 核对案例依赖和导入记录 | `ascend310b-env-check` |
| 分析采集失败或输出偏差 | `ascend310b-camera-debug`、`ascend310b-precision-debug` |

ChatGPT/Codex 提供 5 个只读工具。DSH 可预演任务，获准后再执行。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：让学生先选择技能，再说明所选宿主能否真正采集图像。
-->

---

## 离线判断一条设备记录

把模拟设备行作为 `rawText` 交给 `ascend_check`，指定 `case4`。

```text
| NPU Name | Health | Power(W) |
| 0 310B4  | Alarm  | 12.8     |
```

- 可以确认 310B4，映射到 8T，并记录 Alarm。
- 缺少驱动、CANN 和导入记录，结论为 `incomplete`。
- 省略 `case` 检查核心依赖，传 `all` 检查全部登记依赖。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：换成 310B1 后另记 20T。提醒学生区分未采集、实测失败和推理未验证。
-->

---

## 调试插件能做什么

| 工具 | 用途 |
| --- | --- |
| `ascend_probe` | 读取 SoC、CANN 和驱动，保留缺失项 |
| `ascend_check` | 判断版本配套与验收门 |
| `ascend_debug_plan` | 按 ACL、ATC、OM、DVPP、摄像头分层排查 |
| `ascend_sample_index` | 检索案例 1 至 9 的样例入口 |
| `ascend_board_exec` | 在板端执行白名单只读诊断 |

调试插件先采事实，再给计划；没有证据的结论只能写 `untested`。

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：提醒学生不要在本地冒充板端结果；所有板端结论必须有设备输出。
-->

---

## DSH读取技能的顺序

| 优先级 | 位置 | 适用 |
| --- | --- | --- |
| 100 | `<仓库>/.dsh/skills` | 本仓库，新克隆即生效 |
| 200 | `<仓库>/.agents/skills` | 其他 Agent 约定目录 |
| 之后 | `~/.dsh/skills` | 用户级，跨仓库 |

本仓库已有：

```text
.dsh/skills/ascend310b-writing/SKILL.md
.dsh/skills/ascend310b-debug/SKILL.md
```

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：项目级优先于用户级，所以仓库里的规则不会被个人旧版本覆盖。
-->

---

## 验证昇腾310B技能是否生效

- Skill 只是一份 `SKILL.md`，告诉模型何时调用哪个工具
- DSH 在**会话启动时**加载，更新后要新建会话
- 找不到技能时，请助手检查项目副本，保留本地修改并按需同步。

```text
使用 ascend310b-writing-theory 只读检查附录4。
调用 ascend310b_writing_audit，root 填当前仓库绝对路径，
scope 填 appendix。列出本页的问题、行号和核对依据。
```

<div class="source">教材：`src/appendix/appendix4.md`；脚本：`tools/sync-repo-skills.mjs`</div>

<!--
授课提示：查看真实工具调用记录，区分整个附录的统计和附录4的具体问题。
-->

---

<!-- _class: center -->

## 安全边界

1. 先看计划，再批准执行
2. 只修改工作区里的指定文件
3. 不执行删除、格式化、系统级安装
4. API Key 不写进代码、文档或 GitHub
5. 结论必须能从命令输出或文件内容验证

<div class="source">教材：`src/appendix/appendix4.md`</div>

<!--
授课提示：用一次"选错工作区"的演示说明为什么要先问路径；不要用真实 Key 做演示。
-->

---

<!-- _class: center -->

## 课堂任务与小结

**任务**：用ChatGPT/Codex或DSH完成一次教材审校，并留下测试记录。

- 工作区路径截图
- 一次 `ascend310b_writing_audit` 的输出
- 一条失败边界：哪些没有验证、为什么
- 一句话总结：插件和 Skill 各自解决了什么问题

<div class="source">教材：`src/appendix/appendix4.md` §4–§7</div>

<!--
授课提示：任务按"测试记录"评分，不按界面截图是否好看评分；未验证项必须明确写出。
-->
