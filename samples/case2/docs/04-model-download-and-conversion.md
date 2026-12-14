# 模型下载与转换

## 下载

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case2`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/1ae05f56502275f161742bc0e9086c85f1e514da/case2)固定到 `1ae05f56502275f161742bc0e9086c85f1e514da`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 2 --tier "$TIER" --output models
python ../download_case_models.py --case 2 --tier "$TIER" --output models --check
```

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

也可用 `python scripts/download_models.py --tier "$TIER" --om` 只取 OM。每档 20 个 OM 都直接放在 `models/` 下。升级时请新建目录，避免与旧版本同名文件混用。

## 用同一批 ONNX 比较不同骨干

使用新版转换脚本时，MobileNetV4 的 Conv Medium、Conv Large、Hybrid Medium 和 Hybrid Large 会自动加上 `--disable_reuse_memory=1`。如已有旧 OM，请新建转换目录，脚本默认跳过同名文件。查看[异常定位和 COCO 精度](10-coco500.md)。

完整对照需要 5 个 SSD300 和 15 个 SSDLite320。两板都从同一版本下载 ONNX 并在板上重新转换，单独使用 `compare-models` 目录，避免混用默认 OM 和历史对照文件。原 SSD300 仓库的 `ssd300_resnet151.onnx` 包含 3、8、36 个残差块，对应 ResNet-152 的前三个阶段。统一模型库按 `ssd300_resnet152.onnx` 收录，保留原 SHA-256。

在案例工作目录中的 `samples/case2` 执行，先激活 `ascend` 和 CANN。8T 转换 MobileNetV4 Hybrid 时曾因内存不足中断，可限制编译进程数。编译和测速分开执行。

```bash
set -e
TIER=8T  # 20T 板改为 20T
case "$TIER" in
  8T) soc=Ascend310B4; export TE_PARALLEL_COMPILER=1 MAX_COMPILE_CORE_NUMBER=1 ;;
  20T) soc=Ascend310B1 ;;
  *) exit 1 ;;
esac
python ../download_case_models.py --case 2 --tier "$TIER" --format onnx --output compare-models
python ../download_case_models.py --case 2 --tier "$TIER" --format onnx --output compare-models --check
python scripts/convert_onnx_to_om.py --model-dir compare-models --soc-version "$soc" \
  --extra-arg=--precision_mode=allow_fp32_to_fp16
python ../download_case_datasets.py --case 2 --output coco32
python ../download_case_datasets.py --case 2 --output coco32 --check
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for f in compare-models/*.onnx; do
  name=$(basename "$f" .onnx)
  python scripts/benchmark_ssd.py --om "compare-models/$name.om" --report "reports/$TIER/$name.json"
done
```

复测时另选报告目录。只想试一个模型时，在转换命令末尾追加 `compare-models/ssd300_resnet18.onnx`，保留 `--model-dir compare-models`，同时将循环中的 `compare-models/*.onnx` 换成同一路径。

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
