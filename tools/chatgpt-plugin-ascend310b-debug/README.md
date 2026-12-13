# ChatGPT 昇腾310B 调试插件

这是独立于 `tools/dsh-plugin-ascend310b-debug/` 的 ChatGPT 插件实现。它通过本地 stdio MCP 将受限的昇腾310B 调试能力提供给 ChatGPT 和 Codex，不加载 DSH、Cordis 或 DSH 前端。

提供与 DSH 同名的 15 个昇腾310B专用技能，执行范围限于下表的 5 个工具。离线传入非空 `rawText` 无需 SSH 配置。用 `case1` 至 `case9` 选择案例，`all` 核对全部登记依赖，默认只检查核心依赖。只读探测不创建 MindSpore 设备上下文，缺少该证据时需要补充记录。

初版只开放只读工具：

| MCP 工具 | 作用 |
| --- | --- |
| `ascend_probe` | 读取板端 SoC、档位、CANN、驱动和 `acl` 导入事实，或解析既有记录 |
| `ascend_check` | 将环境事实标记为 `out-of-scope`、`incomplete`、`observed-fail` 或 `untested` |
| `ascend_debug_plan` | 根据症状给出带停止条件的分层排查路径 |
| `ascend_sample_index` | 检索本仓库中相关的教材样例入口 |
| `ascend_board_exec` | 通过 SSH 执行一条白名单内的只读诊断命令 |

它不会暴露任意 shell、ATC、下载、apt 安装、摄像头/音频写入、串口登录或 NPU reset 等状态变更能力。这些能力继续由原 DSH 插件承担，直到具备 OAuth、审计日志和逐次人工授权的 ChatGPT 写操作方案。

COCO mAP 评测是一个受控例外：用户明确授权后，可由本地受审计流程在
`ascend` 环境固定安装 `pycocotools`。安装不得使用 `--user`，不得写入
`base`，不得改动 CANN、驱动或固件；安装前后需记录 Python 路径、包版本、
导入路径和对应 8T/20T 板卡证据。插件本身仍只提供只读 MCP 工具。

## 本机配置

复制 [config.example.json](config.example.json) 到 `C:\Users\\<用户名>\\.ascend310b-debug\\config.json`，填写真实主机名和 SSH key 对应的 target。配置文件不能提交，也不能写入密码、token 或私钥。插件只接受 `HwHiAiUser`，且 target 的 `workdir` 必须严格是：

```text
/home/HwHiAiUser/Documents/Ascend310/workspaces
```

Windows PowerShell 示例：

```powershell
cd D:\Github\Ascend310\tools\chatgpt-plugin-ascend310b-debug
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
codex plugin marketplace add D:\Github\Ascend310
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
