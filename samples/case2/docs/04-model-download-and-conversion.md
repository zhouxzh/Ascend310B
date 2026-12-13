# 模型下载与转换

## 下载

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case2`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/d1e5ed882b5908bd5ebfe7048bc22b36fc66c910/cases/case02)固定到 `d1e5ed882b5908bd5ebfe7048bc22b36fc66c910`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 2 --tier "$TIER" --output models
python ../download_case_models.py --case 2 --tier "$TIER" --output models --check
```

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

也可用 `python scripts/download_models.py --tier "$TIER" --om` 只取 OM。8T 的对照模型位于 `models/SSDLite320/`，主线模型位于 `models/`。

## ONNX → OM

在配置好 CANN/ATC 的板端执行：

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/convert_onnx_to_om.py --soc-version Ascend310B4
```

20T / Ascend310B1 必须显式传：

```bash
python scripts/convert_onnx_to_om.py --soc-version Ascend310B1
```

默认 `DEFAULT_SOC_VERSION=Ascend310B4`，不要把这个默认值当成目标板事实。

常用参数：

```text
--input-shape auto                 根据文件名推断 300/320
--input-name input
--input-shape input:1,3,320,320
--no-input-shape
--dry-run
--force
--extra-arg=--precision_mode=allow_fp32_to_fp16
```

`infer_input_size()` 只看文件名：`resnet`/`ssd300` → 300，`mobilenet`/`ssd320` → 320。无法识别时必须手工给 `--input-shape` 或 `--no-input-shape`。

转换后必须检查：

- ATC 退出码；
- 目标目录实际存在 `.om`；
- OM 大小和 SHA-256；
- NPU backend 能加载；
- 输出 prior 数和 decoder 规格一致。
