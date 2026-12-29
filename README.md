# 昇腾 310B 实战教材与案例仓库

[![License](https://img.shields.io/badge/license-CC0%201.0-lightgrey.svg)](LICENSE)
[![VuePress](https://img.shields.io/badge/VuePress-2.0-3aab95)](https://vuejs.press/)
[![pnpm](https://img.shields.io/badge/pnpm-10-ff6b35)](https://pnpm.io/)

这是一本以昇腾 310B 为目标平台的边缘 AI 教材，同时包含可在真实开发板上运行的章节示例和完整案例。书稿源码、运行代码、工程文档和生成输出分开维护。根[LICENSE](LICENSE)采用CC0 1.0；模型、数据集、第三方源码和板端软件不自动继承该许可，分别以其来源清单和许可证为准。

作者：周贤中（zhouxzh@gdut.edu.cn）

**教材电子书**：[下载整本教材 PDF](https://github.com/zhouxzh/Ascend310B/releases/latest/download/ascend310-textbook.pdf) · [查看版本与发布说明](https://github.com/zhouxzh/Ascend310B/releases/latest) · [2026-12-08 版分册 PDF](https://github.com/zhouxzh/Ascend310B/releases/download/textbook-pdf-2026-12-08/chapter-pdfs.zip)

## 先回答“我该看哪里”

| 目标 | 入口 |
| --- | --- |
| 第一次了解仓库 | 本页 |
| 查找仓库治理、发布流程和环境矩阵 | [`docs/README.md`](docs/README.md) |
| 阅读完整理论教程 | [`src/book/README.md`](src/book/README.md) |
| 阅读实践案例教程 | [`src/experiment/README.md`](src/experiment/README.md) |
| 运行某个案例 | [`samples/README.md`](samples/README.md)，然后进入对应 `samples/caseN/README.md` |
| 运行案例 7：智能相册 | [`samples/case7/README.md`](samples/case7/README.md) |
| 安装配套 DSH 插件 | [`tools/README.md`](tools/README.md) |
| 理解本仓库为什么这样分目录 | [`docs/governance/repository-structure.md`](docs/governance/repository-structure.md) |

根 README 是项目首页和快速起步页；它不替代 `docs/README.md`。`src/` 承载教程正文，`samples/` 承载可运行代码和案例工程文档，`docs/` 只记录仓库治理、发布流程、环境矩阵和跨项目审计。完整职责表以 [仓库目录与文档职责](docs/governance/repository-structure.md) 为准。

## 仓库结构

```text
Ascend310/
├── README.md                 # 项目首页和快速起步
├── docs/                     # 仓库治理、发布流程、环境矩阵和跨项目审计
├── src/                      # VuePress/Pandoc 书稿源文件
│   ├── book/                 # 理论教程
│   ├── experiment/           # 实践案例教程
│   └── appendix/             # 附录
├── samples/                  # 章节示例和 case1-case9 可运行代码
├── tools/                    # DSH 插件源码、插件安装和 skill 同步入口
├── scripts/                  # 教材课件、网页和证据处理脚本
├── tmp/                      # 唯一仓库内临时工作区；内容忽略，README 跟踪
├── latex/                    # PDF 主文件、手写前言与导读、生成产物
└── .github/                  # CI 和仓库自动化
```

`caseN` 是稳定机器路径，案例的中文名称、关键词和教程路径登记在 [`samples/case-index.json`](samples/case-index.json)。目录的详细契约见 [`samples/CASE_LAYOUT.md`](samples/CASE_LAYOUT.md)。

## 本地书稿开发

本地电脑只负责 VuePress、Markdown、前端和纯 Python 代码检查；CANN、ATC、ACL、OM、`npu-smi` 和 NPU 推理必须在真实昇腾 310B 开发板执行。

环境要求：Node.js 18+、pnpm 10+。安装依赖并启动站点：

```bash
pnpm install
pnpm docs:dev
```

## 构建和预览两个网站

教材正文用相对 Markdown 链接，例如 `../experiment/case3.md`。Marp 课件用相对 HTML 链接，例如 `../experiment/case3.html#src-experiment-case3-om-timing`。GitHub 源码、模型、数据集和论文保留外部链接。两个网站从同一份源码构建，域名、路径和预览端口在 [site-config.mjs](scripts/site-config.mjs) 维护。

| 站点 | 构建 | 输出目录 | 本地预览 |
| --- | --- | --- | --- |
| GitHub Pages（310b.asia） | `pnpm docs:build:github` | `dist/github/` | `pnpm docs:preview:github`，打开 `http://127.0.0.1:8181/` |
| 310b.cn | `pnpm docs:build:310b` | `dist/310b/` | `pnpm docs:preview:310b`，打开 `http://127.0.0.1:8182/` |

同时生成两站时执行以下命令。课件生成和渲染检查只运行一次，随后分别检查两站的内部链接、锚点和站点地图。预览命令在两个终端分别执行，修改源码后需要重新构建。

```bash
pnpm docs:build:all
git diff --check
```

`pnpm docs:build` 保留原有的单站构建入口，输出到 `src/.vuepress/dist/`。向 `main` 推送后，GitHub Actions 只发布 `dist/github/`。两个站点共用的 `public/` 目录不放 `CNAME`。

### 独立发布 310b.cn

在 Linux 服务器上准备可写的 `DEPLOY_ROOT`（例如 `/var/www/310b.cn`），把 Nginx 网站根目录指向其下的 `current` 软链接。部署需要 `flock`、`cmp`、`tar`、`sha256sum` 和 GNU `find`、`ln`、`mv`。确保 `releases/` 与 `retained-assets/` 位于同一文件系统。确认 SSH 主机密钥并配置密钥登录，在当前终端设置 `DEPLOY_HOST`、`DEPLOY_USER`、`DEPLOY_ROOT`，端口 `DEPLOY_PORT` 默认 22。不要提交服务器凭据。

若已核验的主机密钥保存在独立文件中，通过 `DEPLOY_KNOWN_HOSTS` 指定该文件。生产目录由 root 管理时，在已获授权且支持非交互 sudo 的部署账号上设置 `DEPLOY_SUDO=1`。

首次启用兼容规则时，在 `310b.cn` 的 HTTPS `server` 块中引入 [Nginx 配置片段](scripts/nginx-310b-site.conf)，将其中的 `/var/www/310b.cn` 改为实际的 `DEPLOY_ROOT`。如果已有匹配 `/assets/` 或 `/presentation/assets/` 的规则，将片段中的 `try_files` 回退合并进去。运行 `nginx -t` 验证后再重载。旧 `/Ascend310B/` 地址会以 HTTP 301 跳转到对应地址，查询参数会保留。

1. 运行 `pnpm docs:build:310b` 并检查预览。
2. 运行 `pnpm docs:deploy:310b --dry-run` 检查本地压缩包，不连接服务器。
3. 确认要发布时再执行 `pnpm docs:deploy:310b`。服务器核对 SHA-256 后解压到新的 `releases/<版本>/`，将当前版本和新版本的带指纹静态资源归档到 `retained-assets/`，再切换 `current`。首次启用时也会归档仍在 `releases/` 内的旧版本资源。保留 `retained-assets/` 供旧页面请求资源。回滚时把 `current` 指回原版本即可。

历史课件图片曾按源路径生成地址。多个旧版本使用同一地址时，归档优先保留首次启用时 `current` 中的图片。新课件图片的地址随文件内容变化。

## 生成 PDF 和课件

正式电子书的 Markdown 到 LaTeX/PDF 转换入口是 `convert-vuepress.sh`。在 `latex/` 中维护排版主文件 `book.tex` 和三份 `manual-*.tex` 源稿。章节、案例、附录的正文从 Markdown 生成，修改正文时请编辑对应的 Markdown 源稿。

教学演示的源文件和目录清单在 [`src/presentation/README.md`](src/presentation/README.md)。构建前运行 `pnpm docs:slides:check`，完整放映页由 `pnpm docs:slides` 生成；只重建一份课件可用 `node scripts/build_presentation.mjs --only=<slug>`。

## 配套 DSH 插件

[`tools/`](tools/README.md) 存放与本教材配套的 Ascend 310B 调试和写作插件：

- [`昇腾310B调试`](tools/dsh-plugin-ascend310b-debug/README.md)：只面向 Ascend 310B1/310B4，提供板端事实探测、版本配套判定、分层调试计划、样例索引和只读诊断命令。其他芯片会被标记为不适用。
- [`昇腾310B写作`](tools/dsh-plugin-ascend310b-writing/README.md)：与 ChatGPT 写作插件保持相同的 18 个技能，并以 DSH 原生工具提供教材审计、文风检查、构建和框图审计等能力。

调试插件通过仓库根目录的 `node tools/install-dsh-plugins.mjs --profile desktop` 打包安装：安装器会生成带内容哈希的 tarball、调用 `dsh plugin add`，并核对安装版本和文件内容；不要手工复制或软链源码目录。源码审核记录在 [`installation-audit.md`](tools/dsh-plugin-ascend310b-debug/docs/installation-audit.md)。

写作插件源码位于 [`tools/dsh-plugin-ascend310b-writing`](tools/dsh-plugin-ascend310b-writing/README.md)，与 [`tools/chatgpt-plugin-ascend310b-writing`](tools/chatgpt-plugin-ascend310b-writing/README.md) 保持相同的 18 个技能。DSH 侧使用原生 Host 工具，不带 MCP 服务端；ChatGPT 侧通过 MCP 暴露对应工具。运行 `npm run skills:sync` 和 `npm run skills:check` 可同步/校验项目级技能副本。配套项目级 skills 已提交在 [`.dsh/skills/`](.dsh/skills/)：`ascend310b-cann-development` 负责 310B 程序开发、CANN 合同和板端验收，`ascend310b-case-testing` 负责从 GitHub commit 与 Hugging Face revision 重建案例，`ascend310b-debug` 负责故障定位；写作侧按 `ascend310b-writing-theory`（理论章节）、`ascend310b-writing-case`（面向初学者的案例教材）、`ascend310b-writing-presentation`（Marp 课件）、`ascend310b-writing-docs`（仓库/案例 docs）、`ascend310b-code-docs`（源码 API/docstring）、`ascend310b-writing-academic`（学术论证）、`ascend310b-curriculum-planning`（教材计划）、`ascend310b-writing-vuepress`、`ascend310b-writing-latex`、`ascend310b-writing-markdown` 和 `ascend310b-writing-dot` 分工。

## 案例运行原则

进入具体案例后，始终先阅读该案例的 `README.md`。它只给出当前默认环境、启动命令、部署边界和最短排障路径。需要 API、模型、硬件验收或历史记录时，再从该案例的 `docs/README.md` 进入专题文档。

- 案例统一从[教材模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main)的 `main` 分支下载模型，按案例清单校验文件大小及 SHA-256。发布测试从 GitHub 的固定 commit 获取程序，记录实际使用的模型摘要及来源版本；不要把作者电脑上的模型、ONNX/OM、数据集或未提交源码复制到板端后当作复现证据。
- 案例课堂数据统一从[教材数据集仓库](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main)的 `main` 分支获取练习包或索引，在案例目录运行 `python scripts/download_datasets.py`，添加 `--check` 可离线校验。
- 模型、数据集、个人照片、数据库、FAISS、OM 和运行报告默认不提交版本库。
- 文档中的板卡、CANN、驱动、固件、IP 和模型 hash 必须与同一份证据关联。
- “通过”必须区分语法检查、转换、ACL 数值、任务质量、性能、UI 和硬件验收，不能用一种证据替代另一种。
- 仓库服务和案例默认面向局域网；不要把板端管理接口直接暴露到公网。

## 许可证

仓库的许可文件为 [CC0 1.0](LICENSE)。第三方模型、数据集和固件遵循各自的许可说明。
