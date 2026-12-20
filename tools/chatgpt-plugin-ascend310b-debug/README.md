# ChatGPT 昇腾310B 调试插件

这是独立于 `tools/dsh-plugin-ascend310b-debug/` 的 ChatGPT 插件实现。它通过本地 stdio MCP 将受限的昇腾310B 调试能力提供给 ChatGPT 和 Codex，不加载 DSH、Cordis 或 DSH 前端。

提供与 DSH 同名的 16 个昇腾310B专用技能，本机 stdio 提供 17 个工具，HTTP 仅提供 5 个只读工具。离线传入非空 `rawText` 无需 SSH 配置。用 `case1` 至 `case9` 选择案例，`all` 核对全部登记依赖，默认只检查核心依赖。只读探测不创建 MindSpore 设备上下文，缺少该证据时需要补充记录。

## 两种入口共有的只读工具

| MCP 工具 | 作用 |
| --- | --- |
| `ascend_probe` | 读取板端 SoC、档位、CANN、驱动和 `acl` 导入事实，或解析既有记录 |
| `ascend_check` | 将环境事实标记为 `out-of-scope`、`incomplete`、`observed-fail` 或 `untested` |
| `ascend_debug_plan` | 根据症状给出带停止条件的分层排查路径 |
| `ascend_sample_index` | 检索本仓库中相关的教材样例入口 |
| `ascend_board_exec` | 通过 SSH 执行一条白名单内的只读诊断命令 |

## 本机受控操作

stdio 入口另有 12 个工具，复用 DSH 的执行代码。HTTP 入口提供只读工具。

- 接入设备用 `ascend_discover`、`ascend_serial_probe`、`ascend_serial_exec`、`ascend_ssh_key_setup`。
- 外设测试用 `ascend_camera_capture`、`ascend_microphone_record`、`ascend_speaker_test`、`ascend_play_recording`。
- 任务与文件用 `ascend_board_run`、`ascend_model_download`、`ascend_apt_install`、`ascend_ui_capture`。

默认只返回预览。助手必须把目标、操作、参数和预期影响展示给用户，取得本次明确确认后，才可用原参数附加 `previewId`、`dryRun: false` 和 `allowStateChange: true` 执行。预览编号只在同一进程内有效，五分钟到期，执行后不能重用。编号用于绑定参数，不能证明真人已同意，执行时必须在客户端的 MCP 表单中明确同意。客户端不支持表单、取消或拒绝确认时，仅可预览。预览不验证设备在线或现场权限。

本机配置中的 `discoveryCidrs` 仅填写获准的实验室私有 IPv4 网段（/24 至 /30），默认不启用发现。串口使用明确指定的 `serialPort`。SSH 目标从配置选取。

DSH 桌面端用户可在 `~/.ascend310b-debug/config.json` 增加 `dshProfile`，指向自己的 `~/.dsh/profiles/desktop/cordis.patch.yml`（Windows 使用绝对路径）。插件将复用 DSH 的目标、默认目标、SSH 密钥及已配置的具体串口。对于与 profile 中目标完全匹配的设备，安装工具在本机读取 `sudoPassword`（其次为 `serial.password`），通过 SSH 标准输入传给 sudo。首次公钥配置复用 DSH 登录凭据。凭据无需重复录入。

独立配置仍支持 `credentialTarget` 和环境变量 `ASCEND310B_SSH_PASSWORD`、`ASCEND310B_SERIAL_PASSWORD`、`ASCEND310B_SUDO_PASSWORD`。禁止把凭据放入参数、对话或仓库。

板端任务限定为 ascend 环境，不开放提权、破坏性操作或退出沙箱的开关。任务命令仍会执行代码，审核时要核对脚本内容、目录和影响。网页截图仅允许配置中的主机，输出填写简单 PNG 文件名。截图、密钥、设备记录与操作摘要位于用户目录下的 `.ascend310b-debug`，其中 `actions.jsonl` 只记录时间、工具名、摘要和执行阶段。任务返回不等于硬件验证通过。

维护共享实现时修改 DSH 源码，随后从仓库根目录运行 `node tools/sync-repo-skills.mjs`。用 `npm run skills:check` 检查副本，再分别运行两端测试。

## 本机配置

复制 [config.example.json](config.example.json) 到 `C:\Users\\<用户名>\\.ascend310b-debug\\config.json`，填写真实主机名和 SSH key 对应的 target。配置文件不能提交，也不能写入密码、token 或私钥。插件只接受 `HwHiAiUser`，且 target 的 `workdir` 必须严格是：

```text
/home/HwHiAiUser/Ascend310B
```

Windows PowerShell 示例：

```powershell
cd D:\workspace\Ascend310\tools\chatgpt-plugin-ascend310b-debug
npm ci
$env:ASCEND310B_CONFIG = "$env:USERPROFILE\.ascend310b-debug\config.json"
npm start
```

桌面插件安装时会用同一默认路径读取配置；设置 `ASCEND310B_CONFIG` 可以覆盖该路径。插件的本地 MCP 入口是 `mcp/server.js stdio`，HTTP 模式仅用于手工 Inspector 调试。

服务默认只监听 `127.0.0.1:8787/mcp`。它需要 Node.js 20 或更高版本，SSH 使用本机已有的密钥/agent；不会弹出密码输入框。

## 连接 ChatGPT

在能操作本地仓库的桌面端打开 Ascend310，直接提出请求。

> 请从当前课程仓库安装并启用昇腾310B调试插件，用模拟日志进行离线验证，不连接开发板。

本仓库已提供 `.agents/plugins/marketplace.json`。安装到本机 ChatGPT/Codex 桌面端后，重启应用，在 Plugins Directory 的“Ascend310 本地插件”中安装“昇腾310B 调试”。本地 MCP 进程由桌面端自动以 stdio 启动，不需要保持 HTTP 服务运行，也不需要公网 tunnel。

手工注册命令：

```powershell
codex plugin marketplace add D:\workspace\Ascend310
codex plugin list --marketplace ascend310-local --available
codex plugin add ascend310b-debug@ascend310-local
```

安装后重启 ChatGPT 桌面端，在新对话中输入 `@` 选择插件，再从“探测开发板”开始。若要从外部 ChatGPT Web 使用私有板卡，另行配置 Secure MCP Tunnel 和认证；不要直接把本地 HTTP 端口暴露到公网。

完整只读命令及参数见 [命令白名单](lib/safety.js)。例如 `npu-smi info`、`cat /etc/os-release` 和 `v4l2-ctl --list-devices`。不接受额外参数。

## 验证

```powershell
npm test
npm run check
```

这些检查不会连接开发板、运行 CANN/ACL、执行 ATC 或访问摄像头。连接后请先用 `ascend_probe` 和一条 `npu-smi info` 的 `ascend_board_exec` 验证 SSH 与事实采集，再在目标板上开展后续硬件验证。
