---
name: ascend310b-env-check
description: 昇腾310B专用。核对 conda 激活、Python 3.9.25、cpython-39-aarch64-linux-gnu、PYTHONNOUSERSITE=1、CANN、PyACL 和 aclruntime。面向 310B1/310B4。
---

# 昇腾310B统一环境检查

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 核对步骤

向 ascend_check 传入 case1 至 case9 中的目标案例编号，或传 all 检查全部登记依赖。逐项区分包存在和导入成功。缺少 MindSpore 上下文时请求补充板端记录。

## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
