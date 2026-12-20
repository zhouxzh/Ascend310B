# DSH 昇腾310B写作插件

`dsh-plugin-ascend310b-writing` 是 `tools/chatgpt-plugin-ascend310b-writing` 的 DSH 原生写作插件。两端保持相同的 18 个技能，并提供对应的 13 个工具名称。DSH 侧通过 `lib/index.js` 把能力注册成 DSH 原生 Host 工具，**不使用也不提供 MCP 服务端**；ChatGPT 侧才需要 MCP 适配层。

本套件仅适用于 Ascend310 仓库或用户明确指定的昇腾310B任务。内容包括：

- 教材、工程文档和代码文档的写作技能；
- `ascend310b_writing_audit`、`ascend310b_writing_style` 等 13 个写作工具；
- 教材构建、课件与网页检查、推送门禁和 TikZ 神经网络框图审计。

## 使用

工具参数与 ChatGPT 写作插件一致。`root` 传当前 Ascend310 检出的绝对路径；也可以在 DSH profile 为本插件设置 `repoRoot`/`tutorialRoot`，或设置 `TUTORIAL_WRITING_ROOT`。

例如，以下路径为示例，应替换为本机仓库的绝对路径：

```text
ascend310b_writing_audit root=D:/workspace/Ascend310 scope=book
ascend310b_writing_style root=D:/workspace/Ascend310 scope=book
ascend310b_writing_build root=D:/workspace/Ascend310 target=site
```

教材构建默认只预检；只有需要生成产物且用户明确确认时才传 `confirm: true`。

## 安装与验证

在仓库根目录运行：

```powershell
node tools/install-dsh-plugins.mjs
node tools/install-dsh-plugins.mjs --check
```

本地测试：

```powershell
node tools/dsh-plugin-ascend310b-writing/test/parity.mjs
node tools/dsh-plugin-ascend310b-writing/test/host.mjs
```

`parity` 校验技能内容与 ChatGPT 插件一致、13 个工具名称对应，并确认 DSH 插件不包含 MCP 入口；`host` 用临时 `defineTool` stub 校验 DSH 原生工具注册及真实调用。

## 共享实现来源

写作实现与技能最初来自同仓库的 `tools/chatgpt-plugin-ascend310b-writing`，许可见 `LICENSE` 和 `THIRD_PARTY_NOTICES.md`，来源说明见 `SOURCE.md`。DSH 与 ChatGPT 使用各自的工具注册方式，实现文件允许按宿主需要调整，不要求保持逐字节一致。
