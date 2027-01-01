---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "第2章：CANN软件栈"
---

<!-- _class: cover -->

# 第2章：CANN软件栈

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从模型转换到推理与性能分析



<!--
让学生预测从一份 ONNX 到第一次分类结果，需要准备哪些文件。
-->

---

<!-- header: "第2章：CANN软件栈　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 沿着ONNX → ATC → OM → msame解释五层架构的分工
- 读懂ATC的输入约定并完成版本检查
- 用msame把OM变成可观察的运行结果
- 区分编译耗时、模型执行耗时和端到端耗时

> 核对输入 → 转换OM → 运行推理 → 用msprof定位耗时


<!--
请学生先画出 ONNX 到 OM 的箭头，再指出 ATC 和 msame 分别在何处使用。
-->

---

<!-- header: "第2章：CANN软件栈　›　**CANN 软件架构**" -->


<!-- _class: section -->

# 01

## CANN软件栈与模型约定

---

<!-- _class: center -->

## 从ONNX到分类结果，怎样检查每一步？

| 阶段 | 关键输入 | 核心动作 | 产物 | 首先证明什么 |
|---|---|---|---|---|
| 模型交换 | 训练框架导出ONNX | 固定图、算子与张量约定 | `.onnx` | 输入语义是否明确 |
| 离线编译 | ONNX、目标SoC、输入形状 | 图优化、算子选择、内存规划 | `.om` 与编译日志 | 编译器是否完成 |
| 工件检查 | OM路径与目标平台 | 大小、哈希、文件名、版本核验 | 可追踪工件记录 | 文件身份是否可信 |
| 运行验证 | OM与匹配的输入 | ACL加载、执行、输出、释放 | `msame` 日志与结果 | 该组合能否实际执行 |

ATC成功、OM存在、推理成功是三项独立检查。任何一项没有记录，都不能用下一项的结果替代。


<!--
请学生在图上圈出 ATC 与 msame，分别指出它们的输入和产物。
-->

---

<!-- _class: visual -->

## 从推理与训练应用到昇腾处理器

![异构AI应用通过AscendCL使用CANN五层能力](../book/img2/CANN_Architecture.png)


<!--
从上到下带读：应用、AscendCL、服务层、编译层、执行层和基础层。强调 ATC 只属于编译层，不负责应用服务和运行时资源生命周期。
这里的处理器名称用于说明架构层次。实际转换应使用目标设备对应的SoC版本。
-->

---

<!-- _class: visual -->

## 计算服务层如何支持框架接入、算子调用与调优？

![框架适配器、昇腾算子库和调优引擎及其分支](../book/img2/CANN_Service.png)

<!--
沿算子库分支区分神经网络计算、线性代数、集合通信和媒体处理。沿调优分支比较算子、子图、梯度调优与模型压缩。各组件按架构中的用途归类，实际可用工具随版本变化。
-->

---

<!-- _class: visual -->

## ATC负责编译，执行器负责运行模型

![计算编译层的图编译与TBE，以及计算执行层的运行管理、图执行、通信和预处理](../book/img2/CANN_CompileExecute.png)

<!--
图（a）区分图编译和算子编译。图（b）说明运行时怎样与图执行器、通信库和预处理组件协作。
原架构图另有 ACE → exec_ext 的连线，未注明该标识的含义，不据此推断组件职能。
-->

---

<!-- _class: visual -->

## 计算基础层如何为执行任务提供资源？

![昇腾基础层的操作系统适配、共享虚拟内存、设备虚拟化和主机设备通信](../book/img2/CANN_Base.png)

<!--
请从主机提交输入、设备计算和主机取回结果三个动作说明内存与通信的作用。图中处理器为架构示例，设备虚拟化能力取决于产品和软件版本。
-->

---

<!-- _class: center -->

## 五层架构各自回答一个问题

| 层次 | 主要职责 | 课堂追问 |
|---|---|---|
| 计算语言接口 | 设备、上下文、流、内存、模型和媒体API | 应用从哪里进入CANN |
| 计算服务层 | 算子库、图调优、梯度优化与模型压缩 | 谁来复用和优化计算 |
| 计算编译层 | ATC、图编译与TBE算子开发 | 前端图如何变成设备可执行体 |
| 计算执行层 | Runtime、图执行、AIPP与DVPP | 任务怎样被调度和搬运 |
| 计算基础层 | 共享虚拟内存、虚拟化和主机设备通信 | 谁负责管理这些资源 |

CANN的复杂度来自跨层协作。排障时必须先确定故障发生在哪一层。


<!--
让学生用自己的话说明 ATC、Runtime、AIPP 和 DVPP 各自在哪一层，避免把所有问题都归因于 NPU。
-->

---

<!-- _class: center -->

## CANN与CUDA：目标相近，抽象不同

| 维度 | CANN | CUDA |
|---|---|---|
| 硬件绑定 | 昇腾达芬奇架构 | NVIDIA GPU |
| 主要优化对象 | 模型图、算子融合与设备执行 | 通用并行核函数与线程组织 |
| 预处理配合 | AIPP、DVPP进入设备侧链路 | 通常由框架与推理引擎组合实现 |
| 观察手段 | 日志、精度Dump、Profiling | 日志、Profiler与调试工具 |

共同点是都需要把模型或程序转换成设备指令。差异在抽象层次、硬件耦合和软件生态。


<!--
不要把生态成熟度描述成单一输赢。课堂重点是理解两套栈的抽象对象和证据工具不同。
-->

---

<!-- header: "第2章：CANN软件栈　›　**开发环境与工具检查**" -->

## 安装Toolkit后，还要检查哪些组件？

<div class="split lesson"><div><h3>开发工具</h3><p>Toolkit提供转换和分析工具。加载环境脚本后，在同一终端查找atc和msprof。</p></div><div><h3>板端运行</h3><p>核对驱动、固件和CANN的版本配套，再确认已安装对应310B的算子包。</p></div></div>

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
command -v atc
command -v msprof
```

<!-- 先让学生判断找不到命令与模型转换时缺少算子分别需要查哪一层。 -->

---

<!-- header: "第2章：CANN软件栈　›　**ONNX 与 ATC 转换**" -->

<!-- _class: center -->

## ONNX不是“万能模型文件”，而是一份约定

- **Model Proto** 保存版本、生产者和图入口等元数据。
- **Graph Proto** 描述节点、输入、输出与初始化器。
- **Node Proto** 给出算子类型、输入输出张量和属性。
- **Tensor Proto** 保存权重、形状和数据类型。
- ATC只支持目标CANN版本实际覆盖的算子、控制流和数据类型。


<!--
让学生区分“ONNX 文件能打开”和“ONNX 要求能被目标 CANN/ATC 接受”。动态控制流、自定义算子和极端 Shape 都要单独核对。
-->

---

## ATC如何编译完整模型和单个算子？

<div class="split" style="grid-template-columns: 63% 1fr"><figure><img src="../book/img2/atc.png" alt="（a）完整模型编译，（b）单算子编译"><figcaption>ATC模型转换框架</figcaption></figure><div><ol><li>先确定目标芯片和验证范围。</li><li>图（a）中，ATC解析计算图，优化并编译模型。</li><li>图（b）中，ATC读取JSON描述，单独编译该算子。</li><li>在设备上加载对应的OM文件，核对输出。</li></ol></div></div>


<!--
子图（a）展示完整模型编译，子图（b）展示单算子编译。两路分别生成 OM 文件。课堂强调 ATC 是编译阶段，不是运行时服务。
-->

---

<!-- _class: center -->

## ATC做的事不只是文件后缀转换

- 解析模型并把节点映射到统一中间表示。
- 进行图准备、拆分、融合和形状推理。
- 根据目标硬件选择算子实现与精度策略。
- 规划权重重排与内存复用。
- 输出OM，并留下转换日志和融合摘要。


<!--
转换成功是编译结果，不是精度或性能结果。融合摘要只能说明图优化发生了什么，不能替代运行和数值验证。
-->

---

<!-- _class: center -->

## 版本检查：ATC之前先固定四个对象

| 检查对象 | 8T板 | 20T板 | 通过标准 |
|---|---|---|---|
| SoC与档位 | `Ascend310B4`，8T | `Ascend310B1`，20T | `npu-smi` 实际显示一致 |
| CANN环境 | 同一shell加载8.0.0 | 同一shell加载8.0.0 | `set_env.sh` 生效 |
| Toolkit与Kernels | 同一发布号 | 同一发布号 | 版本不混装 |
| 模型输入输出规格 | `1×3×224×224` | `1×3×224×224` | 名称、布局和精度一致 |

目标参数在 `310B4` 或 `310B1` 前加 `Ascend`。健康状态另记。


<!--
先确认板卡和环境，再运行 ATC。8T 与 20T 用各自的 soc_version，不能复用同一个编译目标来掩盖版本身份。
-->

---

## 在model目录中将ResNet50转成OM

```bash
export TE_PARALLEL_COMPILER=1
export MAX_COMPILE_CORE_NUMBER=1
atc \
  --model=resnet50.onnx \
  --framework=5 \
  --output=resnet50 \
  --input_shape="actual_input_1:1,3,224,224" \
  --soc_version=Ascend310B4
```


在样例的model目录执行。20T将目标改为 `Ascend310B1`。

<!--
逐项解释 framework=5、静态 input_shape、output 前缀和 soc_version。两个并行度变量用于降低编译资源压力，不是性能优化结论。
-->

---

<!-- header: "第2章：CANN软件栈　›　**模型输入与首次推理**" -->

<!-- _class: section -->

# 02

## 从模型转换到第一次推理

---

<!-- _class: center -->

## ATC返回成功后，怎样找到正确的模型？

<div class="split lesson"><div><h3>转换前</h3><p>核对ONNX输入名、形状和数据布局。</p><p>目标芯片为8T时选Ascend310B4，20T时选Ascend310B1。</p></div><div><h3>转换后</h3><p>根据输出前缀找到生成的OM文件。</p><p>记录目标芯片和文件摘要，与板上文件核对。</p></div></div>

> 同名的两个OM文件，怎样判断哪一个来自刚才的转换？


<!--
让学生在转换命令中圈出输出路径和目标芯片，再把文件摘要与转换记录配对。
-->

---

<!-- _class: center -->

## 输入文件的字节数对吗？

输入为 `1 × 3 × 224 × 224`，每个FP32元素占4字节。

```bash
wc -c < ./data/dog1_224_float32.bin
```

预期字节数为1 × 3 × 224 × 224 × 4 = **602,112**。

> 如果把RGB写成BGR，文件大小会改变吗？


<!--
通道次序不改变元素总数。还要核对训练时的颜色顺序、归一化和布局。
-->

---

<!-- header: "第2章：CANN软件栈　›　**构建与运行 msame**" -->

## 怎样从源码得到msame可执行文件？

在开发板下载Ascend tools的源码，进入其中的msame目录。以下命令按默认安装路径设置编译环境。

```bash
cd tools/msame
export DDK_PATH=/usr/local/Ascend/ascend-toolkit/latest
export NPU_HOST_LIB="$DDK_PATH/runtime/lib64/stub"
./build.sh g++
```

将生成的 `out/msame` 复制到包含model和data的样例目录。

<!-- 解释编译阶段为什么要能找到头文件与链接库。构建工具完成后，还需加载目标 OM 并检查输出。 -->

---

<!-- _class: center -->

## msame怎样完成一次推理？

- 初始化ACL，打开设备并创建上下文与流。
- 加载OM，读取模型输入输出描述。
- 把与模型输入输出规格匹配的二进制输入送入设备。
- 执行推理，把结果写到指定目录。
- 卸载模型，并按顺序释放流、上下文和设备。


<!--
把 msame 定位成运行时烟测工具。它证明加载和执行链，不证明数据预处理一致，也不替代完整精度和性能基准。
-->

---

<!-- header: "第2章：CANN软件栈　›　**图像预处理与结果分析**" -->

## 一张JPG不能直接喂给msame

<div class="split"><figure><img src="../book/img2/dog1_1024_683.jpg" alt="ResNet50 示例输入图片"><figcaption>教材中的示例图片，仅用于说明输入预处理。</figcaption></figure><div><ol><li>读取为RGB。</li><li>缩放到256×256。</li><li>中心裁剪到224×224。</li><li>转为float32并按通道归一化。</li><li>变为NCHW，加入batch维。</li></ol></div></div>


<!--
预处理必须与训练和 ATC 的输入规格一致。顺序、均值、方差、颜色通道或布局任一改变，都可能让 msame 正常执行但输出异常。
-->

---

## 怎样把预处理后的输入交给msame？

回到包含 `model` 和 `data` 的样例目录，确认msame位于当前目录。

```bash
./msame \
  --model "./model/resnet50.om" \
  --input "./data/dog1_224_float32.bin" \
  --output "./out" --outfmt BIN
```


<!--
请学生先指出模型、输入和输出目录，再预测哪些日志能说明执行完成。
-->

---

## 从msame日志核对执行顺序

从教材样例中找出加载、执行、输出和资源释放四个阶段。

```text
[INFO] acl init success
[INFO] load model model/resnet50.om success
[INFO] model execute success
[INFO] output data success
[INFO] unload model success
[INFO] end to finalize acl
```

关键不是某一行单独出现，而是加载、执行、输出和释放按顺序完成。


<!--
沿日志找出加载、执行、取回与卸载四步。请学生指出若缺少执行行，还需查什么。
-->

---



<!-- header: "第2章：CANN软件栈　›　**msprof 性能分析**" -->

<!-- _class: section -->

# 03

## 一次推理的时间花在哪里？

---

<!-- _class: center -->

## 用性能分析工具解释一次慢请求

<div class="split lesson"><div><h3>先画清计时范围</h3><p>从收到图片到返回类别，依次标出预处理、传输、执行与后处理。</p></div><div><h3>再读时间线</h3><p>在msprof中找出耗时长的算子和空闲间隔。</p><p>用同一批输入复测改动。</p></div></div>

> 模型执行只占4 ms，整个请求用了20 ms。执行提速一倍能省多少？


<!--
课堂假设各段串行且其他部分不变。只省 2 ms，端到端耗时变为 18 ms。
-->

---

## 用固定输入准备一次可重复的测量

在板端进入性能样例目录。将已核验的ResNet50模型放在model目录，下面以8T为例。

```bash
cd samples/chapter2/msprof_resnet50
python scripts/prepare_input.py \
  --output data/resnet50_input_1x3x224x224.bin
SOC_VERSION=Ascend310B4 bash scripts/convert_model.sh \
  model/resnet50.onnx reports/build/resnet50_bs1
```

固定随机输入能减少轮次间差异。评估分类准确率还要换用带标签的图片。

<!-- 模型输入为一个 1×3×224×224 的 float32 张量。让学生核算输入文件的字节数。 -->

---

## 先单独运行推理程序，检查输出

```bash
python -B scripts/run_om.py \
  --model reports/build/resnet50_bs1.om \
  --input data/resnet50_input_1x3x224x224.bin \
  --output reports/smoke/output.bin \
  --summary reports/smoke/run_summary.json \
  --warmup 5 --loops 20
```

每个输出值占4字节。若模型输出1000个float32，文件应有 **4000字节**。还要检查数值是否有限。

<!-- 文件大小正确时，仍需排除 NaN 和无穷大。程序只对同步模型执行调用计时。 -->

---

## 采集110次，为什么只统计100次？

```bash
bash scripts/run_msprof.sh \
  reports/build/resnet50_bs1.om \
  data/resnet50_input_1x3x224x224.bin \
  reports/run1 10 100
```

<div class="split lesson"><div><h3>前10次预热</h3><p>程序先执行相同的输入，让首次执行的额外开销与稳定阶段分开。</p></div><div><h3>后100次测量</h3><p>在设备迭代记录中排除预热，再统计中位数、P95和最大值。</p></div></div>

<!-- 重复实验时更换输出目录。脚本调用 msprof 启动 Python 程序，末尾两个参数由推理程序使用。 -->

---

<!-- header: "第2章：CANN软件栈　›　**性能报告判读**" -->

## 四种视图分别能回答什么问题？

| 想弄清的问题 | 查看哪一项 | 先看什么 |
|---|---|---|
| 设备何时空闲？ | Timeline | 主机提交与设备执行的间隔 |
| 哪个接口耗时长？ | api_statistic | 加载、拷贝与执行调用 |
| 哪次推理突然变慢？ | step_trace | 迭代编号与耗时 |
| 优先优化哪种算子？ | op_statistic | 各类算子的累计时间占比 |

> 设备长时间空闲时，先沿时间线往前找，看看它在等哪一步。

<!-- 迭代耗时字段单位为微秒。请学生把 13000 微秒换算成毫秒。 -->

---

## 一次32 ms的迭代会怎样影响判断？

ResNet50，Ascend310B4（8T），CANN 8.0.0，FP16，批量为1。每轮预热10次，再统计100次设备迭代。

| 轮次 | 中位数（ms） | P95（ms） | 最大值（ms） |
|---|---:|---:|---:|
| 1 | 12.974 | 13.048 | 32.163 |
| 2 | 12.984 | 13.038 | 13.105 |
| 3 | 12.995 | 13.072 | 13.127 |

三轮的中位数都在13 ms左右。要解释首轮峰值，需查看那次迭代附近的时间线。

<!-- 请学生分别用典型耗时和最慢一次回答客户的问题。首轮异常的原因还不能从表中确定。 -->

---

## 课堂练习：卷积耗时减半能省下多少时间？

<div class="split lesson"><div><h3>第一轮的算子统计</h3><p>Conv2D累计耗时约1297 ms，占全部算子时间的91.6%。</p><p>先检查卷积的输入布局与融合情况。</p></div><div><h3>估算优化收益</h3><p>假设卷积耗时减半，其余算子不变，累计算子时间可减少约45.8%。</p><p>端到端收益还受预处理、传输和等待影响。</p></div></div>

> 课堂任务：用同一输入复测，分别报告设备迭代耗时和请求总耗时。

<!-- 引导学生区分算子累计时间、设备迭代时间与应用端请求时间的分母。 -->
