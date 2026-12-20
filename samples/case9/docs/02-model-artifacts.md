# 模型产物

## 教材模型下载来源

[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case9)固定到 `b1a498e2af91da8e44aec6e7569d3c5ac743190f`。MindSpore 从 `case9/mindspore/<配置名>/` 获取权重及分词器。静态 KV 使用 8T 的 `release-8t-static-kv.lock.json` 或 20T 的 `20t-acl-b1-download.lock.json`，按锁选择 `om/8T` 或 `om/20T`。每组九个文件中，五个从模型库下载，四份描述和锁文件由 `configs/contracts/` 随源码提供。请使用包含这些文件的同一版本源码。校验失败时保留旧数据，换用独立目录重试。

20T 描述契约和历史 OM 锁中的路径已脱敏，源码下载锁随之更新。模型文件、张量合同及模型 SHA-256 保持原值；已安装的历史描述契约通过候选锁中明确登记的原摘要兼容。重新执行 20T 资产获取时，工具仅对两份完全匹配旧摘要和字节数的本地元数据执行原子替换，其他资产仍按固定清单校验。

## 锁定发布产物集

发布配置档存储于`configs/release-model.json`。每个产物都有不可变的仓库修订、相对文件名、字节数和SHA-256。`configs/release-artifacts.lock.json`将配置档绑定到已验证的硬件与运行时元组。

| 产物 | 必需角色 |
| --- | --- |
| `model.safetensors` | Qwen权重 |
| `tokenizer.json` | 分词器实现数据 |
| `config.json` | 模型架构配置 |
| `tokenizer_config.json` | 分词器元数据 |
| `vocab.json`、`merges.txt` | 分词器词表资源 |
| `generation_config.json` | 生成元数据 |

在 `~/Ascend310B/samples/case9` 下执行 `python scripts/download_models.py` 和 `python scripts/download_models.py --check`。配置文件中的数据根目录填案例目录的绝对路径。权重放在 `models/checkpoints/mindspore/`，静态 OM 按算力存放在 `models/om/`。

## 镜像下载

下载器接受Hugging Face镜像源，但要求发布URL源自`https://huggingface.co`。它只替换源，保留仓库、修订、路径和查询。

```bash
export ASCEND_EDGE_CHAT_DATA_DIR=/opt/ascend-edge-chat-data
python -m ascend_edge_chat model download --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR" \
  --mirror https://hf-mirror.com
```

对于每个产物，下载器都会执行以下序列：

```mermaid
flowchart LR
    accTitle: 经验证的模型下载序列
    accDescr: 每个产物下载到临时分片文件。服务在原子替换目标文件之前校验服务器长度和本地SHA-256。

    remote["锁定版本的HTTPS产物"] --> part["隐藏的.part文件"]
    part --> bytes["Content-Length与字节检查"]
    bytes --> hash["SHA-256校验"]
    hash --> rename["原子重命名"]
    rename --> ready["验证通过的产物"]
```

仅当现有目标已通过两项检查时才保留。失败的临时下载会被移除，且不会修改此前已验证的目标。

## 离线导入

使用一个绝对目录，其中包含精确的锁定文件名和`offline-bundle.manifest.json`。清单必须声明`source_kind`为`offline-bundle`、发布仓库、修订和许可证，以及每个产物的名称、文件名、字节数和SHA-256：

```bash
python -m ascend_edge_chat model import \
  --data-dir /opt/ascend-edge-chat-data \
  --source /mnt/offline/qwen1.5-0.5b
```

导入器会拒绝符号链接、声明源目录之外的路径、缺失或不匹配的来源清单字段、意外大小和错误摘要值。它通过临时文件复制，并且仅在验证后原子重命名。离线导入记录为`offline-bundle`；它不是公开Hugging Face下载的证明。

## Ascend310B4 Static-KV产物集

8T发布不使用20T safetensors配置档。它使用`configs/release-8t-static-kv.lock.json`，该文件将公开Hugging Face仓库`zhouxzh/Ascend310B-Models`固定到修订`b1a498e2af91da8e44aec6e7569d3c5ac743190f`。该锁包含九个产物：

- static-KV ONNX；
- 分词器及分词器配置；
- 控制器/导出契约；
- Ascend310B4 CANN 8.0 OM及描述符契约；
- 上游分词器锁和schema-1 OM来源锁；
- 上游Apache-2.0许可证。

```bash
export ASCEND_EDGE_CHAT_DATA_DIR=/opt/ascend-edge-chat-data-8t
python -m ascend_edge_chat acl download --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR"
python -m ascend_edge_chat acl verify --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR"
```

下载器只接受固定的`hf-mirror.com`源。它拒绝调用方提供的URL、路径穿越、符号链接组件、错误的Content-Length、错误字节数和SHA-256不匹配。验证后，它将公开的schema-1 OM锁保留在`upstream/`下，并在B4 OM旁派生一个schema-2运行时锁。派生锁绑定目标SoC、OM哈希、ONNX哈希、控制器契约和运行时描述符契约。它绝不会覆盖不同的现有运行时锁。

基座模型为修订`7ae557604adf67be50417f59c2c2f167def9a775`上的`Qwen/Qwen2.5-0.5B-Instruct`。公开检查点字节与static-KV产物包记录的源检查点一致。OM和ONNX仍是模型产物，不得提交到Git。

## 每次启动前校验

```bash
python -m ascend_edge_chat verify --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR"
```

该命令首先校验发布锁，然后校验每个模型文件。它会打印路径、大小和SHA-256值，但绝不会将模型复制到Git中。

## 许可证边界

代码仓库采用Apache-2.0许可证。20T Qwen1.5配置档使用[通义千问研究许可协议](https://huggingface.co/Qwen/Qwen1.5-0.5B-Chat/blob/4d14e384a4b037942bb3f3016665157c8bcb70ea/LICENSE)；其再分发和商业使用条款需要单独审查。

8T Qwen2.5基座模型采用Apache-2.0许可证。固定HF产物仓库将上游许可证保留为锁定产物。CANN、ACL、驱动、固件和板端软件仍受各自条款约束。示例代码许可证绝不会对任何模型或OM文件重新授权。

## 维护两档静态 KV 模型

在 `samples/case9` 执行，保留上一级的 `publish_case_models.py`。将 `INPUT` 设为按模型库 `case9/` 结构准备的本地目录，包含 `onnx/`、`tokenizers/`、`licenses/` 和目标档位的 `om/`。

```bash
TIER=8T  # 20T 板改为 20T
INPUT="$PWD/outputs/publish/$TIER/case9"
python scripts/publish/publish_static_kv.py --tier "$TIER" --input-dir "$INPUT" --dry-run
```

工具按下载锁校验九项文件。共享 ONNX、分词器、分词器配置和许可文件沿用原路径，OM 进入 `case9/om/8T/` 或 `case9/om/20T/`。四份本地附件只校验，不上传。旧入口 `publish-20t-b1-acl.py` 默认选择 20T。

默认只检查本地文件。显式指定 `--apply` 时，工具只补交缺失文件，遇到同名不同摘要则停止。请保留输出的完整提交号，核对清单后再统一更新教材固定版本和下载锁。
