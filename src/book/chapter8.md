---
title: "第8章：性能分析与优化"
author: [周贤中]
date: 2026-06-08
subject: "Markdown"
keywords: [性能优化, Profiling, msprof, DVPP, AIPP, 流水线, PyACL]
lang: zh-cn
---

本章不从概念清单开始，而是从几段可以运行的代码开始。读者先建立一个能测量的ResNet18-TinyImageNet推理基线，再逐步观察内存申请、数据搬运、CPU预处理、DVPP图像处理和流水线并发带来的差异。所有样例代码都放在 `samples/chapter8/`，模型文件可直接从Hugging Face仓库 `zhouxzh/resnet18_tiny_imagenet` 下载到本章目录，因此不依赖读者先完成第4章。

本章使用的是Tiny-ImageNet版ResNet18，输入为64x64 RGB图像，输出为200类分类结果。它的绝对FPS不能等同于标准ImageNet 224x224 ResNet18，但内存生命周期、数据搬运、预处理下沉和流水线分析方法是通用的。

## 性能优化先从可测量开始 {#src-book-chapter8-h1}

性能优化的第一步不是改代码，而是把问题拆成可观测的阶段。边缘AI应用通常包含以下链路：

```text
输入采集 -> CPU/DVPP 预处理 -> Host to Device -> NPU 推理 -> Device to Host -> 后处理 -> 输出
```

本章统一记录以下指标：

**表1　性能指标及其含义**

| 指标 | 含义 | 适合回答的问题 |
|---|---|---|
| 平均耗时 | 多次运行的平均阶段耗时 | 系统总体是否变快 |
| p50 | 中位数耗时 | 稳态性能是否符合预期 |
| p95 | 95分位耗时 | 是否存在长尾卡顿 |
| FPS | 单位时间处理帧数 | 吞吐量是否达标 |
| 加速比 | 优化前耗时 / 优化后耗时 | 单项优化是否值得保留 |

测试时需要遵守三个规则：

1. 先预热，再计时。模型加载、首次内存申请和缓存建立会污染第一批数据。
2. 一次只改一个变量。比如只改Buffer复用，不同时改Batch和预处理。
3. 同时看端到端和分阶段耗时。只看 `acl.mdl.execute` 会忽略H2D、D2H和Host阻塞。

## 第8章样例目录 {#src-book-chapter8-h2}

本章代码位于 `samples/chapter8/`：

**表2　性能分析样例文件与用途**

| 文件 | 作用 |
|---|---|
| `01_baseline_resnet_sync.py` | ResNet18同步推理基线，拆分预处理、H2D、Execute、D2H、后处理 |
| `02_buffer_reuse_benchmark.py` | 对比每帧申请ACL资源与复用ACL Buffer/Dataset |
| `03_cpu_preprocess_benchmark.py` | 对比朴素CPU预处理和预分配工作区 |
| `04_dvpp_resize_vs_cpu.py` | 对比DVPP VPC resize与CPU resize |
| `05_pipeline_queue_demo.py` | 对比串行流程与Queue Pipeline |
| `06_aipp_preprocess_compare.py` | 对比CPU预处理与已有静态AIPP OM |
| `tools/download_model.py` | 从Hugging Face下载ResNet18-TinyImageNet的 OM/ONNX 模型 |
| `tools/convert_aipp_resnet18.sh` | 调用ATC生成静态AIPP OM |
| `tools/profile_with_msprof.sh` | 使用 `msprof` 采集应用Timeline |
| `tools/summarize_metrics.py` | 将JSON指标汇总成Markdown表格 |
| `model/resnet18_rgb_static_aipp.cfg` | 静态AIPP配置示例 |
| `model/` | 第8章模型和AIPP配置目录 |

阅读本章时，建议先进入第8章样例目录，后续命令都默认在这个目录下执行：

```bash
cd samples/chapter8
```

本地开发机可以运行语法检查和CPU/模拟样例。以下命令中的 `python3` 指当前已经安装NumPy等依赖的Python解释器：

```bash
python3 -m py_compile *.py tools/*.py
python3 03_cpu_preprocess_benchmark.py --runs 10
python3 05_pipeline_queue_demo.py --simulate --frames 30
```

真实PyACL、DVPP、`msprof` 和 `npu-smi` 验证必须在Ascend 310B上运行：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd ~/Ascend310B/samples/chapter8
python3 tools/download_model.py
python3 01_baseline_resnet_sync.py --runs 100
```

## 工具箱：从轻量计时到系统Profiling {#src-book-chapter8-h3}

### Python分段计时 {#src-book-chapter8-h4}

`perf_counter()` 适合做应用层粗粒度计时。第8章的样例通过 `StageRecorder` 记录每一帧的阶段耗时，并输出JSON：

```json
{
  "metrics": {
    "h2d": {"mean_ms": 0.12, "p95_ms": 0.18, "fps": 8333.33},
    "execute": {"mean_ms": 1.85, "p95_ms": 2.10, "fps": 540.54},
    "end_to_end": {"mean_ms": 3.40, "p95_ms": 4.20, "fps": 294.12}
  }
}
```

这种计时不能替代硬件Profiling，但它有两个优势：代码改动小，能快速判断优化是否有方向。

### msprof：ACL与NPU Timeline {#src-book-chapter8-h5}

`msprof` 是CANN提供的性能采集工具。它能记录Host侧ACL API调用、Runtime任务、Stream Timeline、AI Core指标和部分系统资源信息。

本章提供包装脚本：

```bash
bash tools/profile_with_msprof.sh --name baseline -- \
  python3 01_baseline_resnet_sync.py --runs 200
```

采集后重点观察：

**表3　msprof视图与观测重点**

| 视图 | 观察点 | 常见结论 |
|---|---|---|
| ACL API | `acl.mdl.execute` 调用间隔是否很大 | Host预处理或同步等待过慢 |
| Memcpy | H2D/D2H 是否占比过高 | 输入输出过大或拷贝次数太多 |
| Stream Timeline | NPU计算任务之间是否有大片空白 | NPU在等待Host下发任务或等待数据 |
| AI Core Metrics | Pipe利用率是否低 | 模型算子、Batch或输入尺寸需要继续分析 |

### npu-smi：确认设备状态 {#src-book-chapter8-h6}

`npu-smi info` 用于确认设备是否在线、温度是否异常、功耗是否接近限制。性能测试前后都应记录一次，避免把降频、设备异常或其他进程占用误判为代码问题。

```bash
npu-smi info
```

### msame / ais_bench：独立测模型上限 {#src-book-chapter8-h7}

当应用端到端FPS不理想时，可以用 `msame` 或 `ais_bench` 单独测OM模型。它们绕过业务代码，只关注模型输入输出和Runtime执行，适合回答一个问题：模型本身的推理上限是多少？

如果基准工具显示模型很快，而业务程序很慢，瓶颈通常在预处理、拷贝、后处理或调度。如果基准工具也很慢，才继续考虑模型结构、算子、精度模式和Batch。

例如，在已经进入 `samples/chapter8` 并下载模型后，可以用 `ais_bench` 测普通OM的独立推理耗时：

```bash
ais_bench --model model/resnet18_tiny_imagenet.om --batchsize 1
```

不同CANN版本和安装方式下，`ais_bench` 或 `msame` 的命令行参数可能略有差异；如果本机未安装该工具，可以跳过本节，继续使用本章Python分段计时脚本观察端到端瓶颈。

### ATC/AIPP 与DVPP：把图像工作下沉到设备侧 {#src-book-chapter8-h8}

AIPP能在模型输入侧完成颜色格式处理和归一化，减少Host CPU的像素遍历。示例配置位于：

```text
model/resnet18_rgb_static_aipp.cfg
```

如果只复现实验结果，先下载本章模型资产：

```bash
python3 tools/download_model.py --all
```

这个命令会把普通OM、ONNX、AIPP OM和AIPP配置放到 `model/`。如果需要自己体验离线转换，应在Ascend 310B上重新生成AIPP OM：

```bash
bash tools/convert_aipp_resnet18.sh
```

DVPP适合处理视频编解码、JPEG编解码、VPC resize/crop 等媒体任务。第6章已经介绍DVPP API，本章只关心它在性能优化中的角色：减少CPU图像处理负担，并让数据尽量早地进入设备侧流水线。

## 案例一：建立同步推理基线 {#src-book-chapter8-h9}

先运行基线：

```bash
python3 01_baseline_resnet_sync.py --runs 100
```

这个脚本故意采用低效写法：每一帧都申请Device输入输出内存、创建Dataset、执行推理、复制输出、释放资源。它的价值不是快，而是让问题暴露出来。

核心流程如下：

```python
input_ptr = acl.rt.malloc(input_size, ACL_MEM_MALLOC_HUGE_FIRST)
output_ptr = acl.rt.malloc(output_size, ACL_MEM_MALLOC_HUGE_FIRST)
input_dataset = acl.mdl.create_dataset()
output_dataset = acl.mdl.create_dataset()
acl.rt.memcpy(input_ptr, input_size, host_ptr, input_size, ACL_MEMCPY_HOST_TO_DEVICE)
acl.mdl.execute(model_id, input_dataset, output_dataset)
acl.rt.memcpy(host_out, output_size, output_ptr, output_size, ACL_MEMCPY_DEVICE_TO_HOST)
```

基线需要记录以下阶段：

**表4　同步推理基线的计时阶段**

| 阶段 | 含义 |
|---|---|
| `preprocess` | RGB输入转换为NCHW float32 |
| `alloc_dataset` | 申请输入输出Buffer并创建Dataset |
| `h2d` | Host输入复制到Device |
| `execute` | 模型执行 |
| `d2h` | Device输出复制回Host |
| `free_dataset` | 销毁Dataset并释放Buffer |
| `postprocess` | `argmax` 等轻量后处理 |
| `end_to_end` | 单帧端到端耗时 |

如果 `alloc_dataset` 和 `free_dataset` 占比明显，说明优化方向不是模型，而是资源生命周期。

## 案例二：复用ACL Buffer和Dataset {#src-book-chapter8-h10}

推理服务通常会长时间运行，输入输出张量大小也是固定的。因此更合理的做法是在模型加载后一次性创建输入输出Buffer和Dataset，在每帧循环里只做数据拷贝和执行：

```bash
python3 02_buffer_reuse_benchmark.py --runs 100
```

优化后的流程：

```text
初始化阶段：load model -> create dataset -> malloc input/output buffer
循环阶段：H2D -> execute -> D2H -> postprocess
退出阶段：destroy dataset -> free buffer -> unload model
```

这项优化的判断标准很直接：

1. `alloc_dataset` 和 `free_dataset` 从每帧计时中消失。
2. `end_to_end` 平均耗时下降。
3. `msprof` Timeline中Host侧ACL Runtime调用密度更高，计算任务之间的空白减少。

如果模型很小，Buffer复用的收益会明显；如果模型本身很大，收益占比会下降，但仍然能减少长尾抖动。

## 案例三：CPU预处理为什么容易成为瓶颈 {#src-book-chapter8-h11}

很多边缘视觉应用在NPU推理前会做resize、颜色转换、归一化和HWC到CHW转换。脚本 `03_cpu_preprocess_benchmark.py` 用确定性RGB图像模拟1080p摄像头帧：

```bash
python3 03_cpu_preprocess_benchmark.py --runs 100 --resolution 1920x1080
```

如果想观察更稳定的统计结果，可以在确认本机内存充足后把 `--runs` 增加到500或1000。

脚本比较两种方式：

**表5　CPU预处理方式比较**

| 方式 | 特点 |
|---|---|
| `naive_numpy` | 每帧创建resize、float32、NCHW等中间数组 |
| `workspace_reuse` | 预先创建工作区，循环中复用数组 |

这个案例的学习重点不是把CPU预处理压到最低，而是理解何时应该停止优化CPU。若预处理耗时已经接近或超过模型执行耗时，应优先考虑：

1. 使用DVPP VPC做 resize/crop。
2. 使用AIPP做归一化和部分颜色格式处理。
3. 使用视频链路时，让 VDEC/JPEGD 的输出直接衔接VPC或模型输入。

## 案例四：VPC与CPU resize {#src-book-chapter8-h12}

脚本 `04_dvpp_resize_vs_cpu.py` 生成NV12测试帧，将1080p图像缩小到540p，对比CPU resize和DVPP VPC resize：

```bash
python3 04_dvpp_resize_vs_cpu.py --frames 60 --resolution 1920x1080
```

该脚本包含H2D、VPC resize、同步和D2H，因此测到的是一个完整调用成本，而不是VPC内核的裸耗时。如果DVPP仍然明显领先CPU，说明把resize从Host下沉到设备侧很有价值。如果差距不明显，要继续检查：

1. 输入尺寸是否太小，导致调用开销大于计算收益。
2. 是否每帧都重复创建DVPP Channel、Stream或配置对象。
3. 是否存在多余的 H2D/D2H 拷贝。

## 案例五：AIPP把归一化下沉到模型输入侧 {#src-book-chapter8-h13}

前面的基线脚本使用CPU完成resize、归一化和HWC到CHW转换，然后把 `float32 NCHW` 输入拷贝到Device。AIPP的思路不同：让模型接收 `RGB888_U8` 图像，在模型输入侧完成均值、方差等处理。这样可以减少Host CPU的像素遍历，也能减少输入拷贝字节数。

本章提供静态AIPP配置：

```text
model/resnet18_rgb_static_aipp.cfg
```

先下载本章模型资产：

```bash
python3 tools/download_model.py --all
```

`--all` 会把普通OM、ONNX、AIPP OM和AIPP配置都下载到 `model/`。如果Hugging Face仓库中已经有 `model/resnet18_tiny_imagenet_aipp.om`，可以直接运行后面的对比脚本，不必自己转换。

如果预编译OM下载不成功，或需要为当前板型重建，可以只下载校验过的ONNX，生成普通OM与AIPP OM：

```bash
python tools/download_model.py --onnx
bash tools/convert_aipp_resnet18.sh --plain
bash tools/convert_aipp_resnet18.sh
```

转换脚本读取 `npu-smi` 中的目标SoC，也可传入 `--soc`。带AIPP的工件为 `model/resnet18_tiny_imagenet_aipp.om`。两份OM齐备后，运行Python对比脚本：

```bash
python3 06_aipp_preprocess_compare.py --runs 100
```

这里故意把ATC转换和Python推理对比分成两步。ATC是离线模型转换，可能耗时较长，也可能受板端内存和CANN环境影响；Python脚本只加载已有OM做性能测试，不会在测试过程中调用ATC。

对比脚本会执行两条路径：

1. **原始模型。** CPU先完成预处理，将结果传到设备执行推理，再把输出传回主机，用 `argmax` 选取分数最高的类别。
2. **带AIPP的模型。** 主机准备RGB888格式的8位图像并传到设备。设备完成AIPP预处理和推理，主机取回输出，用同样的方法选取类别并比较结果。

需要注意，AIPP OM的输入不再是 `float32 NCHW`，而是 `uint8 HWC RGB`。因此不能直接拿 `01_baseline_resnet_sync.py` 去跑AIPP OM，必须使用本节的对比脚本或在自己的程序中按AIPP配置准备输入。

对外部读者来说，还有两个容易踩坑的地方：

1. 运行转换脚本前，需要先完成CANN环境配置，并确认当前终端可以直接使用 `atc`。
2. CANN 8.3对 `RGB888_U8` 的 `mean_chn_*` 字段按整数解析，不能直接写123.675这样的浮点均值。本章配置使用 `mean_chn_*: 0` 加浮点 `min_chn_*` 表达ImageNet均值，并用 `var_reci_chn_*` 表示标准差倒数与像素归一化系数的乘积 $1/(255 \times \mathrm{std})$。

ATC是离线转换步骤，第一次编译可能明显慢于普通推理脚本。如果转换耗时异常，应先检查板端负载、可用内存、CANN日志和AIPP配置，再重新运行转换脚本。

## 案例六：串行流程与Queue Pipeline {#src-book-chapter8-h14}

串行流程的单帧耗时为：

```text
T = T_pre + T_infer + T_post
```

三段流水线稳定后的吞吐上限更接近：

```text
FPS = 1000 / max(T_pre, T_infer, T_post)
```

先在本地使用模拟模式理解这个关系：

```bash
python3 05_pipeline_queue_demo.py --simulate --frames 200
```

再在Ascend 310B上使用PyACL模式：

```bash
python3 05_pipeline_queue_demo.py --frames 100
```

流水线优化的目标不是降低单帧端到端延迟，而是提高稳态吞吐。它会引入队列等待，因此p95 latency可能上升；如果业务目标是交互式低延迟，需要谨慎扩大队列深度。

## 作者实测结果 {#src-book-chapter8-h15}

以下对照在同一台Orange Pi AI Pro（Ascend 310B4）上运行。复测时应保持模型、输入和计时区间一致，再比较优化前后的指标。

**表6　板端性能实验条件**

| 项目 | 内容 |
|---|---|
| 设备 | Orange Pi AI Pro |
| NPU | Ascend 310B4 |
| 复现环境 | 激活 `ascend` 并加载板端CANN |
| 数据适用范围 | 采集时 `npu-smi` 报告 `Alarm`，表中数据适合用于同板相对比较 |

以下表格由 `samples/chapter8/tools/summarize_metrics.py` 汇总远端JSON指标生成。由于测试时设备状态为 `Alarm`，数据更适合作为章节教学样例和相对趋势参考；正式项目验收应在设备健康状态正常、无其他进程干扰时重新跑完整评测。

<!-- CHAPTER7_REMOTE_RESULTS_START -->

**表7　各推理变体的耗时与帧率**

| 案例 | 变体 | 平均耗时(ms) | p95(ms) | FPS |
| :----------- | :------------------------ | ---------: | -------: | ---------: |
| ResNet18同步推理 | `naive_alloc_each_frame` | 4.5088 | 4.712 | 221.791 |
| ResNet18 Buffer复用 | `naive_alloc_each_frame` | 4.6047 | 6.8023 | 217.1708 |
| ResNet18 Buffer复用 | `reuse_acl_buffers` | 3.2072 | 3.3509 | 311.7963 |
| CPU预处理 | `naive_numpy` | 0.62 | 0.6821 | 1612.8023 |
| CPU预处理 | `workspace_reuse` | 0.3583 | 0.4154 | 2791.1275 |
| DVPP VPC Resize | `cpu_cv2_resize` | 2.6013 | 2.6659 | 384.4225 |
| DVPP VPC Resize | `dvpp_vpc_resize` | 3.5966 | 3.7102 | 278.0433 |
| AIPP预处理下沉 | `cpu_preprocess` | 3.2319 | 3.3155 | 309.4136 |
| AIPP预处理下沉 | `static_aipp_rgb` | 2.6076 | 2.6283 | 383.5017 |
| Queue Pipeline | `pyacl_serial` | 3.1943 | 3.2332 | 313.0536 |
| Queue Pipeline | `pyacl_queue_pipeline` | 3.993 | 100.0494 | 250.4402 |
| Queue Pipeline | `simulate_serial` | 15.1757 | 15.1942 | 65.8947 |
| Queue Pipeline | `simulate_queue_pipeline` | 8.1233 | 157.4201 | 123.1021 |

样本数、加速比与每个变体的说明见下表。

**表8　各案例的实测加速比**

| 案例 | 样本数 | 加速比 | 说明 |
| --- | --- | --- | --- |
| ResNet18同步推理 | 100 |  | 每帧申请/释放ACL输入输出Buffer和Dataset |
| ResNet18 Buffer复用 | 100 |  | 对照组 |
| ResNet18 Buffer复用 | 100 | 1.436 | 模型加载后一次性创建输入输出Buffer和Dataset |
| CPU预处理 | 200 |  | 每帧创建中间数组 |
| CPU预处理 | 200 | 1.731 | 复用 resize/CHW 工作区 |
| DVPP VPC Resize | 60 |  | CPU resize NV12 Y/UV |
| DVPP VPC Resize | 60 | 0.723 | DVPP VPC resize + H2D/D2H |
| AIPP预处理下沉 | 100 |  | CPU完成 resize/normalize/HWC->CHW后推理 |
| AIPP预处理下沉 | 100 | 1.239 | AIPP接收RGB888_U8并在模型输入侧归一化 |
| Queue Pipeline | 100 |  | Pre -> Infer -> Post串行 |
| Queue Pipeline | 100 | 0.8 | 三段线程通过Queue解耦 |
| Queue Pipeline | 200 |  | Pre -> Infer -> Post串行 |
| Queue Pipeline | 200 | 1.868 | 三段线程通过Queue解耦 |
<!-- CHAPTER7_REMOTE_RESULTS_END -->

从这组数据可以得到五个结论：

1. Buffer复用是确定有效的优化。ResNet18端到端平均耗时从4.6047 ms降到3.2072 ms，提升约1.436倍。
2. CPU预处理里的中间数组分配值得优化。复用工作区后，预处理平均耗时从0.62 ms降到0.3583 ms。
3. DVPP不是简单替换API就一定更快。本章脚本为了教学完整性包含每帧 `dvpp_malloc/free`、H2D和D2H，结果DVPP VPC resize平均3.5966 ms，慢于CPU resize的2.6013 ms。真实视频流水线应复用DVPP资源，并尽量让 VDEC/JPEGD/VPC 输出继续留在设备侧。
4. AIPP在本章模型上有明确收益。原始OM的CPU预处理路径平均耗时为3.2319 ms，AIPP OM的 `RGB888_U8` 输入路径降到2.6076 ms，提升约1.239倍；100次测试中top1匹配率为1.0，最大单点输出差异为0.007812。AIPP改变了模型输入格式，正确的比较对象不是“同一个OM换输入”，而是原始OM的CPU预处理路径与AIPP OM的 `RGB888_U8` 输入路径。
5. Pipeline需要足够重的阶段才有收益。模拟场景中队列流水线从65.8947 FPS提升到123.1021 FPS；但ResNet18小模型的PyACL场景中，队列和线程上下文开销使FPS从313.0536降到250.4402，且p95 latency明显变差。

在 `msprof --output` 指定的目录下，找到本次生成的 `PROF_*` 子目录，再用MindStudio或Ascend Insight打开其中的 `mindstudio_profiler_output`。

远端验证命令：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd ~/Ascend310B/samples/chapter8
PY="$(command -v python)"
$PY -m py_compile *.py tools/*.py
$PY tools/download_model.py
$PY 01_baseline_resnet_sync.py --runs 100 --output outputs/baseline_resnet_sync_remote_latest.json
$PY 02_buffer_reuse_benchmark.py --runs 100 --output outputs/buffer_reuse_remote_latest.json
$PY 03_cpu_preprocess_benchmark.py --runs 200 --output outputs/cpu_preprocess_remote_latest.json
$PY 04_dvpp_resize_vs_cpu.py --frames 60 --output outputs/dvpp_resize_remote_latest.json
$PY 05_pipeline_queue_demo.py --simulate --frames 200 --output outputs/pipeline_simulate_remote_latest.json
$PY 05_pipeline_queue_demo.py --frames 100 --output outputs/pipeline_pyacl_remote_latest.json
$PY tools/download_model.py --all
$PY 06_aipp_preprocess_compare.py --runs 100 --output outputs/aipp_preprocess_remote_latest.json
$PY tools/summarize_metrics.py \
  outputs/baseline_resnet_sync_remote_latest.json \
  outputs/buffer_reuse_remote_latest.json \
  outputs/cpu_preprocess_remote_latest.json \
  outputs/dvpp_resize_remote_latest.json \
  outputs/aipp_preprocess_remote_latest.json \
  outputs/pipeline_pyacl_remote_latest.json \
  outputs/pipeline_simulate_remote_latest.json \
  --output outputs/summary_remote_latest.md
npu-smi info
```

Profiling采集命令：

```bash
bash tools/profile_with_msprof.sh --name baseline-remote-latest -- \
  "$PY" 01_baseline_resnet_sync.py \
    --runs 20 --output outputs/baseline_msprof_remote_latest.json
```

## 调优Checklist {#src-book-chapter8-h16}

**表9　性能问题与调优措施**

| 现象 | 优先检查 | 常见优化 |
| :---------- | :---------------- | :------------------- |
| NPU Timeline有大量空白 | Host是否慢、是否同步等待 | 预处理下沉、异步流水线、减少全局同步 |
| H2D/D2H 占比高 | 输入输出大小和拷贝次数 | 合并Buffer、复用内存、减少回传输出 |
| 每帧耗时抖动大 | 是否每帧 malloc/free | 预分配Buffer、固定Dataset |
| CPU占用高 | resize/cvtColor/normalize 是否在CPU | DVPP、AIPP、C++/NumPy工作区复用 |
| 模型单独基准也慢 | 算子或模型结构 | 改输入尺寸、精度模式、Batch、算子优化 |
| Pipeline FPS不升反降 | 队列太深或阶段不均衡 | 缩小队列、调整线程数、重新划分阶段 |

## 练习任务 {#src-book-chapter8-h17}

1. 将 `01_baseline_resnet_sync.py` 的 `--runs` 从100增至1000，比较p95。
2. 用 `msprof` 采集基线和Buffer复用结果，比较Timeline的Host空白。
3. 修改 `05_pipeline_queue_demo.py --simulate` 的 `--pre-ms`、`--infer-ms`、`--post-ms`，验证吞吐与最慢阶段的关系。
4. 参考 `ReuseResNetRunner` 接入自己的模型，记录优化前后的JSON指标。
5. 用 `tools/download_model.py --all` 获取AIPP OM，或用 `tools/convert_aipp_resnet18.sh` 生成；运行 `06_aipp_preprocess_compare.py`，比较CPU归一化下沉前后的端到端耗时与输出。

<a id="src-book-chapter8-h18"></a>

**小结：** 性能调优先定位瓶颈，再用可复现的指标、Timeline和对比报告验证。
