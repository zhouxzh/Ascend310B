---
name: ascend310b-writing-latex
description: 昇腾310B专用。仅在Ascend310仓库或用户明确指定昇腾310B任务时使用。教材 LaTeX/PDF 写作与渲染验收。用于 convert-vuepress.sh、latex/ 生成物、XeLaTeX 日志、缺字形、未定义引用、锚点丢失、PDF 产物新鲜度和构建失败；必须改 Markdown 源，不手改生成的 latex/*.tex 或 PDF。
---

# 昇腾310B教材LaTeX与PDF验收

本技能仅适用于Ascend310仓库或用户明确指定的昇腾310B相关任务。在其他项目中不自动加载或套用本技能的规则。

本 skill 用于 Ascend310 教材中面向 310B 的 LaTeX/PDF 链路。

## 范围

### 图表题名与印刷验收

图题、表题、子图题和编号与正文同号，当前为 10.5 pt。主模板用 caption 的 font=normalsize，长表标题独立于表身的小字号。组合图由 textbook-captions.lua 生成，子图编号和题名均显式使用 \normalsize。居中排版，换行时仍保持字号。保留多阶段图的分组、步骤编号和箭头，校验浅色填充在灰度打印下仍可区分。

从 Markdown 重新生成章节，在干净目录核验相对图片路径和 PDF。检查普通图、长表、组合图和跨页续图，比较正文与题名的实际字号。PDF 工具若报告 bp，按 72.27/72 换算为 TeX pt。不要只检查源文件设置。

本仓库的正式链路是：

```text
Markdown 源 -> convert-vuepress.sh -> latex/*.tex -> XeLaTeX -> PDF
```

`src/` 是源，`latex/chapters/`、`latex/cases/`、`latex/appendices/`、`latex/*.tex` 和 PDF 是生成物。生成物不手工编辑。

案例在“实践案例”部分按章自动编号：`案例 4` 的节、小节可显示为 `4.1`、`4.2`、`4.2.1`。这些只是 LaTeX 根据源标题层级通过 `chapter/section/subsection` 生成的节编号，不是正文写作提纲或工程报告结构；正文教学顺序由 case/theory skill 决定。不能通过修改生成的 `.tex` 或 PDF 补齐编号，也不能在 Markdown H2–H6 中手写。

## 工作流

1. 先运行 `ascend310b_writing_audit`，清理 Markdown 标题、锚点、链接和图片错误。
2. 需要预览或生成 PDF 时，先运行 `ascend310b_writing_build` 的预检，不带 `confirm`。
3. 用户明确要求生成后，再带 `confirm: true` 启动构建；在同一 MCP 会话将返回的 `jobId` 传给 `ascend310b_writing_build_status` 查看进度和最终结果。
4. 构建后检查：
   - `latex/book.log` 的 LaTeX error；
   - 缺字形；
   - undefined reference/citation；
   - 页面宽度严重溢出；
   - 图片在成书物理尺寸上的节点、边和图例文字字号与正文相同（当前10.5pt，容差±0.5pt）；依据 `dot-print-font-size` 审核及实际PDF渲染逐图复核，必要时调整Markdown图片宽度和源图布局；
   - 每个源 `{#id}` 在生成物中有对应 `\label{id}`。
5. `ascend310b_writing_render` 只用于独立日志体检；如果 build 已自动执行 render，不要重复跑。
6. 推送前运行 `ascend310b_writing_push_check`。

## 字体与特殊字符

- 缺字形先改源 Markdown，不修改生成 `.tex`。
- 数学箭头、符号优先用数学模式，例如 `$\to$`。
- 中文正文使用全角标点；代码块和行内代码保留代码语法。
- 标题前保留空行，避免 `{#id}` 被解析为普通文本。
- 不把 PDF 页面截图当作数值、性能或硬件验收证据。

## 构建失败处理

| 现象 | 先查 | 处理 |
| --- | --- | --- |
| XeLaTeX error | 最新日志和失败行 | 修源 Markdown 或转换器，不手补生成物 |
| 缺字形 | 日志 glyph 名称 | 换数学表达或字体，修源 |
| 未定义引用 | 锚点和目录 | 修标题/引用 |
| `artifact-anchor-unparsed` | 标题前空行、`_` 转义 | 重建无效，修源 |
| PDF 文件被占用 | 生成 `book.xdv` | 用 build 的定点重试，不盲删 PDF |
| 生成物过期 | 源文件与日志时间 | 重新构建再判断 |

## 停止条件

- 日志早于最新源文件。
- 缺字形或未定义引用未清理。
- 生成物锚点与源不一致。
- 只构建成功但用户尚未确认页面/PDF。
