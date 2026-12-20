# 下载并校验 ONNX

[HaGRID 原作者](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/README.md#models)列出的是四份 YOLOv10 预训练权重。教材所用的 ONNX 由这些权重导出，摘要见 [onnx.sha256](onnx.sha256)。程序仓库不含模型文件。

## 按算力下载教材模型

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case8`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/2e8a601c192a800b09fce590d7edfc1281703e8e/case8)固定到 `2e8a601c192a800b09fce590d7edfc1281703e8e`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 8 --tier "$TIER" --output models
python ../download_case_models.py --case 8 --tier "$TIER" --output models --check
```

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

下文的导出与转换只供扩展实验使用。

## 从开发电脑取得课堂模型

本节适用于已取得与清单一致的 ONNX、标签和元数据的课堂。没有这组文件时，直接按[原作者权重下载与导出步骤](../docs/11-weight-provenance.md)生成模型。自行导出的时间戳和路径可能不同，按实际生成的文件建立独立校验清单，不要更改教材的摘要。

在开发电脑上，将需要的三份文件放在 `samples/case8/models/` 下。在本章配套代码的仓库根目录运行下面的命令。固定的板端代码版本不包含这项开发电脑辅助工具。

```bash
python samples/case8/scripts/serve_onnx.py
```

在开发电脑另一个终端中建立 SSH 连接。将 `ascend8t` 换成配置的板端 SSH 别名。连接期间，开发板可以从回环地址下载清单内的文件。服务只提供校验通过的 ONNX、标签和元数据。

```bash
ssh -o ExitOnForwardFailure=yes -R 127.0.0.1:18646:127.0.0.1:18646 ascend8t
```

在刚连接的板端终端执行下列命令。工作目录按[获取程序的步骤](../docs/04-deployment-and-testing.md)准备，使用全新的模型目录。端口已占用时，把转发参数左侧的端口和下面的下载端口一起换成空闲值。

```bash
(
set -e
cd /home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1/models
m=YOLOv10n_gestures
url=http://127.0.0.1:18646
for file in "$m.onnx" "${m}_labels.txt" "${m}_metadata.json"; do
  test ! -e "$file"
  curl -fsSL "$url/$file" -o "$file"
done
sha256sum -c - <<'EOF'
69f2db691a40dd578993d799e3934370f913ddedabeef2f0459d57071a441156  YOLOv10n_gestures_labels.txt
dffc1f3182648f6b1afaa08a129aecea690cc1afd45cabf57cf57899bf3ff184  YOLOv10n_gestures_metadata.json
6b20d9077bb22e9e74cd09cfaef47e4a68d860bb3a3a32e8c9b1e36db7aec49c  YOLOv10n_gestures.onnx
EOF
)
```

三项校验通过后按[板端转换步骤](../docs/03-model-dataset-and-conversion.md)运行 ATC。若要测试其余三个模型，将 `m` 依次换为 `YOLOv10n_hands`、`YOLOv10x_gestures`、`YOLOv10x_hands`，校验时同步换成清单内对应的三行。结束后退出 SSH，在开发电脑服务终端按 `Ctrl+C`。

## 自行导出时校验传输

在开发电脑上进入单个模型的导出目录，确认板端目标目录中没有同名文件。将下面的 SSH 别名换成目标板。

```bash
dest=/home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1/models
sha256sum *.onnx *_labels.txt *_metadata.json > export.sha256 &&
scp *.onnx *_labels.txt *_metadata.json export.sha256 "ascend8t:$dest/"
```

在板端对应的 `models/` 下执行 `sha256sum -c export.sha256`。校验只说明传输前后内容一致。还要核对模型输入形状和标签顺序，并在板端转换后用同一张图片检查输出。

