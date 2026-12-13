---
name: ascend310b-sync-audit
description: 昇腾310B专用。审查 Ascend C 事件、队列、双缓冲和跨核同步。面向 310B1/310B4。
---

# 昇腾310B同步审计

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 核对步骤

按生产者和消费者配对 SetFlag/WaitFlag 与 EnQue/DeQue。检查尾块、提前退出、复用和跨 stream 的等待关系，标出首个缺少依赖的位置。

## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
