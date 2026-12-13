---
name: ascend310b-code-review
description: 昇腾310B专用。按风险审查 PyACL、DVPP、推理服务与资源生命周期。面向 310B1/310B4。
---

# 昇腾310B代码审查

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 核对步骤

从输入尺寸和内存所有权追到异步完成点，检查异常路径与逆序释放。按影响列出文件、行号、触发条件及回归用例。

## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
