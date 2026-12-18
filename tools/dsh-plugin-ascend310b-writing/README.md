# DSH 昇腾310B写作插件

`dsh-plugin-ascend310b-writing` 是 `tools/chatgpt-plugin-ascend310b-writing` 的 DSH Host 版本。两端的写作引擎、13 个工具名称和 18 个技能保持一致；DSH 侧通过 `lib/index.js` 把这些操作注册成 DSH 工具。

本套件仅适用于 Ascend310 仓库或用户明确指定的昇腾310B任务。内容包括：

- 教材、工程文档和代码文档的写作技能；
- `ascend310b_writing_audit`、`ascend310b_writing_style` 等 13 个写作工具；
- 教材构建、课件与网页检查、推送门禁和 TikZ 神经网络框图审计。

## 使用

工具参数与 ChatGPT 写作插件一致。`root` 传当前 Ascend310 检出的绝对路径；也可以在 DSH profile 为本插件设置 `repoRoot`/`tutorialRoot`，或设置 `TUTORIAL_WRITING_ROOT`。

例如：

```text
ascend310b_writing_audit root=D:/Github/Ascend310 scope=book
ascend310b_writing_style root=D:/Github/Ascend310 scope=book
ascend310b_writing_build root=D:/Github/Ascend310 target=site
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

`parity` 校验核心代码、技能和工具名与 ChatGPT 插件一致；`host` 用临时 `defineTool` stub 校验 13 个 DSH 工具注册及真实调用。

## 共享实现来源

核心实现与技能来自同仓库的 `tools/chatgpt-plugin-ascend310b-writing`，许可见 `LICENSE` 和 `THIRD_PARTY_NOTICES.md`，来源说明见 `SOURCE.md`。
