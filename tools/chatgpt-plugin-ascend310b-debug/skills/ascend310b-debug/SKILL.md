---
name: ascend310b-debug
description: 昇腾310B专用。对 310B1/310B4 进行只读环境探测、离线日志分析和分层调试。
---

# 昇腾310B程序调试

执行大型板端编译或遇到编译期间整板失联、重启时，先使用 [崩溃调试技能](../ascend310b-crash-debug/SKILL.md) 中的编译负载与意外重启流程，核对并暂停非必要任务，再决定单任务板端构建或 ARM64 离线构建。

遇到 ROS 2、R550、雷达、TF、SLAM、Nav2 或底盘停车问题，优先使用 [ROS 2 调试技能](../ascend310b-ros2-debug/SKILL.md) 区分现场数据与离线记录。

## 板端调试范围

这个工作流仅覆盖 **Ascend 310B1 / Ascend 310B4**，并且只从目标开发板实际读取的事实中得出结论。

target 的 `workdir` 固定为 `/home/HwHiAiUser/Ascend310B`。`cwd` 仅限仓库及其子目录或 `/tmp/ascend310b-debug/` 外设诊断目录。进入 `samples/caseN/` 后使用 `python scripts/download_models.py` 和按需使用 `python scripts/download_datasets.py`。模型、数据分别落在当前案例的 `models/`、`data/`，不得回退到 home。详见 `ascend310b-case-testing`。

## 调用顺序

用户要求操作开发板时，优先发现并调用本机昇腾310B MCP 工具。系统包安装使用 `ascend_apt_install`，SSH 免密只负责登录。配置 `dshProfile` 后，安装工具自动读取 DSH 管理员凭据，并通过 SSH 标准输入提供给 sudo。无需重复询问用户密码。若当前会话无法发现 MCP 工具，明确检查插件注册和本机 profile 配置，按用户已经授权的操作范围处理。

`ascend_check` 省略 `case` 检查核心依赖，指定 `case1` 至 `case9` 检查对应案例，`all` 检查全部登记包。离线记录不足时标为 `incomplete`，禁止为补证自动连接开发板。

1. 首先调用 `ascend_probe`。若用户已经提供探测记录，传给 `rawText`，不要重复连接开发板。
2. SoC 不在范围内时，停止套用本工作流，明确标记 `out-of-scope`。
3. 然后调用 `ascend_check`，区分缺少事实、观察到的 ACL 导入失败和仍未完成端到端验证的组合。
4. 使用 `ascend_debug_plan` 将症状映射到最早的失败层，遵守每一层的停止条件。
5. 需要补充事实时，仅用 `ascend_board_exec` 执行一条白名单内的只读命令；需要执行板端任务时，按下方操作边界办理。
6. 在建议修改代码或命令前，先用 `ascend_sample_index` 找到相关教材样例。

## 证据纪律

- 结论只使用 `documented`、`inferred`、`observed-pass`、`observed-fail` 或 `untested`。
- 文档没有列出某型号或模型时，结论是 `unknown` 或 `untested`，不是 `unsupported`。
- 分开记录环境、转换、数值一致性、任务准确率、性能和 UI 证据。
- 8T 与 20T 是独立证据集，不能合并或互相替代。
- HTTP 健康检查不等于真实 NPU 推理已通过。

## 边界

本机 stdio 另有 12 个受控工具。发现与接入使用 ascend_discover、ascend_serial_probe、ascend_serial_exec、ascend_ssh_key_setup。采集与回放使用 ascend_camera_capture、ascend_microphone_record、ascend_speaker_test、ascend_play_recording。任务和文件使用 ascend_board_run、ascend_apt_install、ascend_model_download、ascend_ui_capture。HTTP 仅开放原有 5 个只读工具。

每次先预览，向用户说明目标、参数、工作目录和影响。等待明确确认后，才用原参数和 previewId、dryRun=false、allowStateChange=true 提交一次。参数变化或过期须重新预览。不得自批、传密码、扩大范围、修改驱动或固件。预览不是执行结果，执行成功不代表 NPU 推理通过。

实际执行须由用户在 MCP 表单中确认。客户端不支持表单时停在预览，不得改用其他通道绕过确认。

## 受控依赖例外

用户明确授权进行 COCO 评测时，允许通过受审计的本地开发流程向目标板的
`ascend` 环境安装 `pycocotools`。这是评测依赖例外，也不代表允许安装其他包或修改 CANN。

- 只安装到用户的 `ascend` conda 环境；禁止 `pip install --user`，禁止写入
  `base`，禁止替换 Python、CANN、驱动或固件。
- 安装前记录板卡 SoC、Python 路径、`pip` 版本和目标包版本；安装命令必须
  固定版本并使用 `python -m pip`。
- 安装后在同一 `ascend` 环境执行 `import pycocotools`，记录导入路径和版本，
  并将结果分别归档到 8T/20T 证据集。
- 若安装失败，只将该板的 COCOeval 标记为 `observed-fail`；ACL 推理、ATC、
  数值一致性和性能证据仍分别记录，不以缺少评测包推断 NPU 不支持。
