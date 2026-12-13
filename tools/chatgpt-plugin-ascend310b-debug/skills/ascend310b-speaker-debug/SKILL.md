---
name: ascend310b-speaker-debug
description: 昇腾310B专用。检查 ALSA 与 PulseAudio 播放设备、输出路由和静音状态。面向 310B1/310B4。
---

# 昇腾310B扬声器调试

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 核对步骤

从已有日志核对声卡、sink、采样率、通道和退出码。单列操作者听感，未确认时保留 heard=null。不要自动调整音量或播放。

## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
