# DSH 教程写作技能

`ascend310b-tutorial-writing` 是本仓库的 DSH 教程写作入口。它从 `.dsh/skills/` 加载，可以配合 [DSH 写作套件](https://github.com/zhouxzh/dsh-writing-suite)的教材审计工具使用。

两端共用的写作规范在 [tutorial-workflow.md](skills/ascend310b-tutorial-writing/references/tutorial-workflow.md)。编辑后在仓库根目录运行 `npm run skills:sync` 和 `npm run skills:check`，更新 DSH 项目副本与 ChatGPT 插件的规范副本。两个宿主的 `SKILL.md` 各自维护工具调用说明。
