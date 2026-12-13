# Models

已有匹配模型的课堂环境可跳过下载。在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case8`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/d1e5ed882b5908bd5ebfe7048bc22b36fc66c910/cases/case08)固定到 `d1e5ed882b5908bd5ebfe7048bc22b36fc66c910`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 8 --tier "$TIER" --output models
python ../download_case_models.py --case 8 --tier "$TIER" --output models --check
```

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

每档下载四个模型及配套标签和元数据。确认 16 个文件均显示 `OK` 后，可直接进行 OM 推理。
This directory is for generated model artifacts:

- `*.onnx`: exported YOLO models.
- `*.om`: ATC-converted Ascend offline models.
- `*_labels.txt`: class labels generated during export.
- `*_metadata.json`: input/output metadata generated during export.

These files are not source code and are not intended to be committed.

