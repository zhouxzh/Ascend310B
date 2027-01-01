---
name: ascend310b-writing-vuepress
description: 昇腾310B专用。仅在Ascend310仓库或用户明确指定昇腾310B任务时使用。开源网页教材的 VuePress 站点模板与配置。用于 src/.vuepress 的主题、navbar、sidebar、base、frontmatter、静态资源、GitHub Pages 和 docs:dev/docs:build；改站点外壳、导航或网页模板时使用。不手改 dist/.temp/.cache，不把生成站点当成教材源，也不用本 skill 写案例正文或 Marp 课件。
---

# 昇腾310B教材网站与导航

本技能仅适用于Ascend310仓库或用户明确指定的昇腾310B相关任务。在其他项目中不自动加载或套用本技能的规则。

页内图表编号、表题位置与正文引用采用[教材图表规范](../ascend310b-writing-dot/references/textbook-figures-and-tables.md)。

本仓库是面向学生的开源网页教程，站点外壳是 VuePress 2 + vuepress-theme-hope。本 skill 只处理**网页模板和站点配置**，不写理论章节、案例正文或课件内容。

## 范围

### 图表题名验收

全书图题、表题、子图题与编号均与正文同号，当前正文为 16 px。题名用 1rem，表格内不能继承缩小的单元格字号。复核案例、附录局部样式、组合图、长题名换行、行内代码和数学公式。题名居中，保留公式上下标的相对比例。分阶段图遵循 DOT 技能的低饱和度配色及灰度可读要求。

在仓库根目录对构建后的本地预览运行 node tools/chatgpt-plugin-ascend310b-writing/skills/ascend310b-writing-vuepress/scripts/audit-captions.mjs http://127.0.0.1:8182/ 。检查桌面与横、竖屏平板各页的实际计算字号。光栅图片中的题名不会继承 CSS，应另核对原图、缩放宽度和窄栏可读性。

只改这些源文件：

| 文件 | 作用 |
| --- | --- |
| `src/.vuepress/config.ts` | `base`、语言、bundler、Markdown 扩展、忽略规则 |
| `src/.vuepress/theme.ts` | hope 主题、作者、logo、repo、footer、markdown 插件 |
| `src/.vuepress/navbar.ts` | 顶栏：理论 / 实践 / 附录 / 教学演示 |
| `src/.vuepress/sidebar.ts` | 各分区侧栏；课件侧栏由脚本生成 |
| `src/.vuepress/client.ts` | 客户端增强 |
| `src/.vuepress/styles/` | 站点样式，不是 Marp 主题 |
| `src/.vuepress/public/` | favicon、logo、生成后的课件 HTML |
| 分区 README | `src/book/README.md`、`src/experiment/README.md`、`src/appendix/README.md`、`src/presentation/README.md` |

不改：

- `dist/github/`、`dist/310b/`、`src/.vuepress/dist/`、`.temp/`、`.cache/`
- `src/presentation/NN-*.md`（Marp 源，走 `ascend310b-writing-presentation`）
- 案例/理论正文（走 case/theory skill）
- 根目录 `docs/`：只供维护者使用，不属于学生教程，绝不纳入 VuePress 页面、navbar 或 sidebar，也不在本 skill 中改写为教材。

## 站点模板契约

当前站点必须保持：

```text
base: 由 scripts/site-config.mjs 选择，github 和 310b 均使用 /
lang: zh-CN
title: 昇腾310B实战
theme: vuepress-theme-hope
hostname: 从同一站点配置读取，不在正文、导航或模板中固定
repo: zhouxzh/Ascend310B
docsDir: src
```

顶栏四个入口固定为理论教程、实践案例、附录、教学演示。不要把案例页挂到 `/book/`，也不要把课件 Markdown 再编成 VuePress 页面：`pagePatterns` 必须继续排除 `presentation/[0-9][0-9]-*.md`。

课件 HTML 由 `pnpm run docs:slides` 写入 `src/.vuepress/public/presentation/`。sidebar 中课件链接指向 `.html`，由 `pnpm run docs:slides:index:write` 生成；不要手改 `BEGIN GENERATED PRESENTATION SIDEBAR` 区块。

## 页面模板

学生可见页面使用 Markdown 源，不要发明 HTML 模板语言。标准形状：

```markdown
---
title: 案例 9：智能聊天机器人
---

# 案例 9：智能聊天机器人
```

- `title` 必须与冻结名一致。
- 第一章级标题只出现一次，且与文件职责一致。
- H2–H6 只写语义标题，不手写 `1.`、`1.1`、`4.1`；需要网页编号时由主题/计数器/渲染插件生成，保持与 PDF 自动编号一致。
- 图片用 `![说明](相对路径)`，alt 写给学生看的职责/流程，不写 `.dot`、字体或 dpi。
- 正文内容列在 1440 px 视口下约 844 px。教材系统框图/流程图原图目标上限为 `1600×1000`；网页截图上限为 `1600×900`，局部 UI 图上限为 `1280×720`。
- 超过 `1600×1000` 为 warning，超过 `2400×1500` 为 error；超过 `1 MB` 为 warning，超过 `1.5 MB` 为 error。
- 原图自然宽度不应超过实际渲染宽度的 2.5 倍；超过 3 倍时浏览器审核失败，必须重做图片或拆图。
- 不要用超大的图片再靠 CSS/主题缩到正文宽度。先按目标内容列生成，避免文字、箭头和细线被缩小到不可读。
- 代码块必须有语言标记。
- 教材用相对 Markdown 链接，例如 `../experiment/case3.md`。Marp 用 `../experiment/case3.html`，课件目录用 `./22-case3.html`。保留锚点，不写域名或站点前缀。GitHub 源码、HF 和论文仍用完整外链。
- frontmatter 只写 VuePress/theme-hope 支持的字段。

新增页面时跨职责一次改全：源 Markdown 的案例内容由 `ascend310b-writing-case`、理论/附录内容由 `ascend310b-writing-theory` 编写；本 skill 在页面接入中只负责 VuePress 元数据、对应 README 导航索引、`sidebar.ts` 和必要的 `navbar.ts`，不代写正文或决定教学结构。冻结名表仅在用户明确要求新增或改名时按仓库规则同步，不能为了站点接入擅改冻结名。

## 工作流

1. 运行 `ascend310b_writing_audit`，先处理 Markdown error。
2. 改 `.vuepress` 配置或分区 README，不改生成目录。
3. 新增/改名页面时，由 case/theory skill 完成正文；本 skill 同步页面元数据、sidebar 和 README 导航索引，并核对经用户授权的冻结名变更。
4. 运行或复用 `pnpm run docs:dev`，打开对应本地 URL。
5. 运行 `node scripts/check_page_layout.mjs --url <URL>`。
6. 用 `pnpm docs:build:all` 验证双站，分别运行 `pnpm docs:preview:github` 和 `pnpm docs:preview:310b`，核查两站首页、侧栏、教材、放映版往返和站点地图；成功不等于人工通过，`human-review: pending` 只记在外部任务或审查元数据中，不写进学生可见正文、导航文案或页面 frontmatter。
7. 推送前运行 `ascend310b_writing_push_check`，推送后运行 `ascend310b_writing_ci`。

## 本地网页与人工校验

站点外壳改动交用户在浏览器中核对首页、侧栏和目标路由。检查桌面及平板横竖屏效果，保留人工审核环节。

## 本版署名与文章日期

- 两个站点的贡献者栏都只显示“周贤中”。由 `src/.vuepress/config.ts` 统一设置。首页和作者简介保持不显示贡献者栏，Marp放映页不套用该栏。保留Git中的其他贡献者及仓库致谢，后续再版时由作者决定是否调整。
- 使用完整Git历史。Pages检出保留 `fetch-depth: 0`，后续不得再以浅拉取截断历史。用 `git log --follow --format=%at -- <稿件路径>` 追溯改名前的记录，最早和最晚的提交作者时间分别对应首发与最近更新。网页使用上海时区，HTML元数据保留相同时间点。不得用手填日期、文件时间或构建时间覆盖。
- 运行 `pnpm docs:build:all`，逐页检查两套构建的署名、可见日期、更新时间和文章时间元数据。两个站点即使彼此相同，也须与Git比对。出现错误时先修正构建配置。开发预览可能缺少Git信息，须以正式构建为准。
- 发布后核对 `310b.cn` 和 `310b.asia` 的实际页面，包括各分区目录。另查 `310b.com.cn` 的302跳转是否保留路径和查询参数。版权起始年为2025，结束年按上海当前年份计算。

## 双站构建与发布

- `pnpm docs:build:github` 生成 `dist/github/`，预览入口为 `http://127.0.0.1:8181/`。
- `pnpm docs:build:310b` 生成 `dist/310b/`，预览入口为 `http://127.0.0.1:8182/`。
- `pnpm docs:build` 保留原单站构建。GitHub Actions 只发布 `github`。`310b` 使用独立部署配置，未经用户明确授权不推送或部署。

## 路由与资源

- 页面链接使用仓库内相对路径，不用裸 URL 代替内部链接。
- VuePress 公共资源按站点 base 解析。两站共用的 public 目录不放 CNAME。配置以 github、310b 为标识，不使用云服务商名称。
- 移动、改名页面后同步检查图片和课件 HTML 路径。
- 链接到生成物、截图或报告时，确认 CI 新检出中仍然存在。
- 页面出现在 sidebar 之前，先在对应 README 登记。

## 中文与代码混排

含行内代码的中文段落、列表项和说明性表格单元格按行首对齐，避免两端对齐拉开字距。短标识优先整体换行，超宽路径可在容器内折行。代码块保留原有缩进。用1440×1000、1024×768、768×1024三个视口核对实际计算样式、溢出和换行，分别记录页面越界与表格或代码块内部滚动。发现连续长命令时回到教材源文整理步骤。

## 停止条件

- 改了 `base`、hostname、repo 或 docsDir，却没有同步双站构建、预览与 Pages CI。
- 手改了 generated presentation sidebar 或 `dist/`。
- 把 Marp 源编进 VuePress 页面，或把案例正文写进站点配置 skill。
- 页面不在 sidebar 或对应 README 中。
- 相对链接、图片或 public 资源无法解析。
- 没有用户在本地网页上的明确确认，却被描述为最终页面。
