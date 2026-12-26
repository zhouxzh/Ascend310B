---
name: ascend310b-case-testing
description: 昇腾310B专用。用 ascend_sample_index 核对案例入口，检查发布复现记录。面向 310B1/310B4。
---

# 昇腾310B案例复现测试

仅适用于 Ascend 310B1 和 310B4。静态审查先读用户提供的材料。需要板端事实时，优先将脱敏记录作为 `rawText` 交给 `ascend_check`。在线探测先确认目标，再调用 `ascend_probe`。芯片不匹配时停止套用本流程。

## 案例目录和下载入口

ChatGPT 与 DSH 使用相同的案例目录。开发板保留 GitHub 仓库结构，首次用 `git clone <教材公开仓库地址> ~/Ascend310B` 获取源码。已有仓库先检查远端、工作树和运行中的服务，日常更新用 `git pull --ff-only`。发布复现核对公开的完整提交。无需另外建发布目录、复制源码或设置 `RELEASE_ROOT`。

操作从进入案例开始。先激活 `ascend`，设置 `PYTHONNOUSERSITE=1` 并加载 CANN。以下以 Case1 为例，先核对当前提交中的脚本及其 `--help`。缺少入口或参数时标明差异，开发任务中补齐入口，教程和验收只使用已实现的命令。按需下载数据集。

```bash
cd ~/Ascend310B/samples/case1
python scripts/download_models.py
python scripts/download_models.py --check
python scripts/download_datasets.py
```

- Case1 至 Case9 各自在 `scripts/` 提供入口。脚本按自身位置确定案例根目录，不要求读者传 `--case`、`--output` 或调用上级脚本。公共下载、校验和设备识别逻辑可复用 `samples/common/`。程序从同一目录读取资源。
- 模型下载器无参数时识别板端算力，仅下载运行必需文件。识别失败时明确指定 `--tier 8T` 或 `--tier 20T`，禁止猜测。开发电脑用 `--all` 获取本案例全部可用模型。统一参数包括 `--onnx`、`--list`、`--missing-only` 和离线 `--check`。
- ONNX 放入 `models/onnx/`，OM 放入 `models/om/8T/` 和 `models/om/20T/`。原始权重、分词器和配置按需放入 `models/checkpoints/`、`models/tokenizer/`、`models/configs/`。多组件模型在格式或算力目录下按系列分组。导出与转换沿用相同路径。
- 测试数据放入当前案例的 `data/`，原始报告放入 `docs/evidence/`，运行结果放入 `outputs/`。禁止把模型写到主目录、脚本目录、报告目录或其他案例。Git 跟踪清单，忽略模型二进制、数据和运行产物。
- 板端默认通过 `hf-mirror.com` 从清单指定的 `Ascend310B-Models` 和 `Ascend310B-Datasets` 的 `main` 下载。按清单核对字节数和 SHA-256，跳过已验证文件，失败时保留原文件。校验通过后按本案例的实际入口启动和测试。

## 核对步骤

核对 GitHub 固定提交，记录 HF 下载时 `main` 实际解析的 revision、字节数及 SHA-256。重跑历史证据时使用已记录的固定 revision。分列转换、ACL 烟测、精度与性能。缺少来源或哈希时停止发布验收。

## 交付记录

按型号和档位分别写明证据来源、首个异常、缺失项及下一步。实测标记 `observed-pass` 或 `observed-fail`，推断标记 `inferred`，缺证据标记 `untested`。本机受控操作先预览并向用户说明目标和影响。取得明确确认后，用原参数及一次性 previewId 执行。HTTP 仅限只读。
