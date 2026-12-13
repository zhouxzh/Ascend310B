# 模型流水线与 NPU 准入

_说明三个生产模型的准备、ATC 转换、ACL 校验和准入边界。_

---

本文只描述当前模型流水线和板端准入要求，不回填历史板卡转换数字。

## 获取预转换模型

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case7`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/d1e5ed882b5908bd5ebfe7048bc22b36fc66c910/cases/case07)固定到 `d1e5ed882b5908bd5ebfe7048bc22b36fc66c910`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
ASSET="/home/HwHiAiUser/Documents/Ascend310/assets/case7/models/${TIER,,}/d1e5ed88"
python ../download_case_models.py --case 7 --tier "$TIER" --output "$ASSET/models"
python ../download_case_models.py --case 7 --tier "$TIER" --output "$ASSET/models" --check
```

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

按部署手册将新发行目录的 `models` 链接到 `$ASSET/models`，保留源码自带的 8T 登记表副本。下文的 `download-upstream` 只用于从原作者权重重新导出。

## 生产模型

| model_id | 用途 | 输出 | 运行时约束 |
| --- | --- | --- | --- |
| `mobileclip_s0__npu__mixed_fp16` | 英文及通用语义检索 | 512 维 | 图像、文本空间独立 |
| `chinese_clip_rn50__npu__mixed_fp16` | 中文语义检索 | 1024 维 | 图像、文本空间独立 |
| `resnet50_feature__npu__mixed_fp16` | 经典相似图 | 2048 维 | 不与 CLIP 向量混合 |

模型二进制、ONNX、checkpoint、tokenizer 和测试报告默认不进入 Git。`models/registry.json` 只允许已经完成准入的模型。

## 下载和导出

Hugging Face 下载使用镜像：

```bash
export HF_ENDPOINT=https://hf-mirror.com
python prepare_models.py download-upstream --model all --hf-endpoint https://hf-mirror.com
python prepare_models.py export --model all
python prepare_models.py check --model all
```

证书异常时只能在明确隔离的下载操作中使用不安全模式，并在报告中记录；生产服务不允许忽略证书或自动下载模型。

## ATC 转换

ATC 只在真实开发板执行。先确认当前目录是新的版本目录，`models/om` 不指向其他版本的模型。已具备校验过的 ONNX 和分词文件时，可以从 `check` 开始。以下示例用于 20T 的 Ascend310B1，需先启用 `ascend` 和 CANN。

```bash
export MAX_COMPILE_CORE_NUMBER=1
export MULTI_THREAD_COMPILE=0
export TBE_PARALLEL_COMPILER=0
export TE_PARALLEL_COMPILER=1
export ASCENDC_PAR_COMPILE_JOB=0
export TILINGKEY_PAR_COMPILE=0
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export CMAKE_BUILD_PARALLEL_LEVEL=1
export MAKEFLAGS=-j1

bash scripts/collect_system_status.sh
python prepare_models.py check --model all
python prepare_models.py convert --model all --soc-version Ascend310B1
```

转换要求：

- 使用固定 batch=1；
- 使用 `allow_fp32_to_fp16`；
- 对精度敏感算子使用明确的 `keep_dtype` 配置；
- 本次使用 `high_precision`，MobileCLIP 图像分支采用 C0，不传 `--keep_dtype`；
- 在支持该开关的版本关闭图并行，禁用编译缓存；
- `--model all` 依次转换五个组件。8T 使用 `--soc-version Ascend310B4`，若触发低内存保护，逐个指定 `--model` 和 `--component image` 或 `--component text`，核对内存后再加 `--allow-low-memory-single-thread`；
- 不增加 swap 或持久化编译缓存。

`--soc-version` 必须对应实际运行处理器。不同 310B 计算等级的 OM 不预设通用，跨板运行必须单独验证。

## ACL 准入门

准入前检查：

1. ONNX 文件大小和 SHA-256；
2. 输入名称、shape、dtype 和字节数；
3. 输出维度、dtype 和有限值；
4. OM 文件大小和 SHA-256；
5. ACL 初始化、模型加载和串行执行；
6. OM 与 ONNX 归一化向量的余弦相似度不低于 `0.995`；
7. COCO-CN 检索质量和性能证据独立记录。

```bash
python prepare_models.py validate --model all --admit
```

`check` 用种子 310 生成三通道 uint8 图片，调用相册的图像预处理，然后用 ONNX 计算参考向量。文本使用固定种子的词元编号。参考向量计算和 ACL 校验分进程执行。修改预处理后要重新运行 `check`，避免复用旧的输入。

`--admit` 从 ATC 记录读取目标芯片，核对转换命令、ONNX 和 OM 的 SHA-256。分次编译时保留 `reports/model_pipeline/` 下每个组件的 `.atc.json`。更换芯片时要一次登记完整的三个模型，不能在同一份登记表里混用两套 OM。20T 的模型目录连同新生成的 `registry.json` 按[部署说明](01-deployment-and-operation.md)独立保存，仓库默认的 8T 登记表保持不变。

服务端只加载已注册且 hash 匹配的 OM。ACL 初始化失败、模型缺失或准入失败时请求直接报错，不切换 CPU/PyTorch。

## COCO-CN 测试

COCO-CN 是 Case7 唯一公开测试图库。固定测试清单、中文/英文查询、Recall@1/3/5 和性能协议由板端测试脚本生成报告。测试资产放在受管数据目录，不把真实个人照片混入公开测试集。

## 证据边界

以下结论必须分开记录：

| 证据 | 能证明什么 | 不能证明什么 |
| --- | --- | --- |
| ONNX 静态检查 | 输入输出合同正确 | NPU 可执行 |
| ATC 成功 | 指定 CANN/SoC 生成 OM | ACL 数值正确 |
| ACL 数值 | OM 与参考输出一致 | 搜索质量和端到端性能 |
| Recall | 测试查询的检索质量 | 其他数据集表现 |
| P50/P95 | 指定板卡和协议的延迟 | 另一块板卡的性能 |

任何未取得当前板端报告支持的数字都标为“待验证”。
