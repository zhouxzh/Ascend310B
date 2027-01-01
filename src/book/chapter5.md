---
title: "第5章：MindSpore应用开发"
author: [周贤中]
date: 2026-10-16
subject: "Markdown"
keywords: [MindSpore, MindNLP, 静态图, 自动微分, MindIR, MindSpore Lite, Ascend310B]
lang: zh-cn
---

第3章用 `torch_npu` 把PyTorch模型迁移到昇腾，第4章用PyACL直接操作运行时和内存；本章介绍第三条路线：**在昇腾上用MindSpore完成从张量、网络、训练到端侧推理闭环**。三条路线并不互斥。PyTorch迁移适合已有训练脚本的团队，PyACL适合需要精确控制设备资源的底层工程，MindSpore则把网络定义、自动微分、图编译和昇腾执行放在同一套框架内，并用MindIR作为可交付的中间表示。

本章也承担一个容易被忽略的任务：**把“MindSpore”这个词拆开**。读者在工程现场看到的其实是四个互相独立、各自带版本的东西：

**表1　MindSpore推理所涉及组件及职责**

| 组件 | 职责 | 不能和谁混为一谈 |
| --- | --- | --- |
| MindSpore（全量框架） | 张量、算子、自动微分、训练与Ascend图执行 | 不是CANN，也不是MindSpore Lite |
| MindSpore Lite | 端侧/云侧轻量推理运行时，加载MindIR或 `.ms` | 与全量MindSpore是**两个运行时**，ABI与算子集不同 |
| MindNLP | 建立在MindSpore之上的NLP模型与加载器集合 | 不是MindSpore自带模块，loader覆盖范围随版本变化 |
| CANN / 驱动 / 固件 | 算子编译、运行时、设备访问 | 由不同安装包提供，升级其中一个会让另一些失配 |

全章沿用本仓库的证据标注：`documented` 表示厂商文档明确给出；`inferred` 表示由配套关系推得但未在目标板验证；`observed-pass` 与 `observed-fail` 表示在记录过的板卡、版本和输入条件下实测成功或失败；`blocked` 表示前置条件未满足，**不等于硬件不支持**；`not-run` 表示尚未执行。

第5.3至5.10节使用 `samples/chapter5/` 样例。双板复测环境为 `aarch64`、CANN `8.0.0`、MindSpore `2.4.10` 和MindSpore Lite `2.4.1`。第5.11节的大模型实验使用 `Ascend 310B1 / 20T`。复现时按小节选择对应的板型和软件版本。

## 本章定位与学习路径 {#src-book-chapter5-h1}

本章不重复第3章的PyTorch语法，也不替代第4章的ACL细节。它回答四个问题：

1. MindSpore在昇腾软件栈里处在哪一层，和CANN、PyACL的边界在哪里；
2. 如何用Tensor、`nn.Cell`、`ops`、`Dataset` 写出一个能跑在310B上的网络；
3. 静态图、自动微分和优化器如何组织成一次可复现的训练；
4. 模型保存成CKPT或MindIR之后，如何在端侧推理，以及当前310B上哪些路径已经实测通过、哪些仍然阻断。

推荐阅读顺序与前置章节的关系：

**表2　MindSpore学习顺序与相关章节**

| 顺序 | 章节 | 与本章的关系 |
| --- | --- | --- |
| 先读 | 第2章CANN软件栈 | 理解ATC、算子、运行时如何支撑框架 |
| 先读 | 第4章PyACL应用开发 | 理解设备、Context、Stream、内存的生命周期 |
| 本章 | 第5章MindSpore应用开发 | 框架级开发与MindIR交付 |
| 后读 | 第6章DVPP图像与视频处理 | 媒体数据在框架外的处理方式 |
| 后读 | 第9章 模型量化 | 量化与精度取舍 |

阅读本章需要的基础：Python基础（附录 3）、会使用SSH登录开发板（附录 1、附录 2）、完成CANN环境变量配置（第2章）。若尚未在板上跑通 `import acl`，请先回到第4章，因为本章所有板端命令都假定CANN运行时可用。

## MindSpore在异构计算栈中的位置 {#src-book-chapter5-h2}

### 从框架到硬件的纵向分层 {#src-book-chapter5-h3}

一次MindSpore推理或训练，自上而下经过这些层次：

![MindSpore与Ascend 310B软件栈关系图](img5/mindspore_ascend_stack.png){#fig:mindspore_ascend_stack .center .text-flow width=86.5mm .screen-diagram}

*图1　MindSpore与Ascend 310B软件栈关系图*

关键性质：**MindSpore不直接访问硬件寄存器**。它把算子图交给CANN的图引擎和运行时，再由驱动访问设备。因此下面两类错误必须分开定位：

- “算子不支持”“图编译失败”“build_from_file崩溃”属于**框架/图编译层**；
- “`acl` 初始化失败”“设备找不到”“内存分配失败”属于**运行时/驱动层**。

第4章强调的PyACL生命周期管理在MindSpore下依然成立，只是被框架封装起来了。当服务在加载模型阶段崩溃时，先把这两层切开，能省掉大量无效尝试。

### MindSpore与PyACL、PyTorch的分工 {#src-book-chapter5-h4}

**表3　MindSpore、PyTorch与PyACL的分工**

| 维度 | MindSpore | PyTorch + torch_npu | PyACL |
| --- | --- | --- | --- |
| 抽象层次 | 框架级 | 框架级 | 运行时级 |
| 网络定义 | `nn.Cell` + `construct` | `nn.Module` + `forward` | 不涉及 |
| 自动微分 | `value_and_grad` 原生支持 | 依赖autograd | 不涉及 |
| 图执行 | 静态图（`GRAPH_MODE`）或动态图 | 依赖图编译与算子映射 | 手写图与执行 |
| 交付格式 | CKPT、MindIR | `.pt`、ONNX | OM |
| 典型场景 | 框架内训练与端侧推理 | 已有PyTorch资产迁移 | 精细控制设备资源 |

对本书其余章节的衔接：第4章的OM路线与本章的MindIR路线是**两条并行的交付路径**，不要把MindIR当作OM使用，也不要假设OM能被MindSpore直接加载。

## 环境与版本配套 {#src-book-chapter5-h5}

### 安装前必须确认的四件事 {#src-book-chapter5-h6}

1. 板卡型号与算力档位：本书主要在 `Ascend 310B4 / 8T` 上验证，`310B1 / 20T` 结论必须单独记录，二者不可互相引用性能数字。
2. CANN版本与 `set_env.sh`：未source环境时，`import mindspore` 可能成功，但实际执行阶段才失败。
3. Python版本与wheel的ABI标签：例如 `cp39` 只能装在Python 3.9环境。
4. 是否存在用户site与conda环境混用：这是本章最常见的假故障来源。

### 环境核验脚本 {#src-book-chapter5-h7}

在同一个板端shell中激活 `ascend` 并加载CANN，然后运行 `samples/chapter5/check_mindspore_env.py`。脚本分别启动子进程检查各个运行时的导入，再在Ascend上比较FP16和FP32加法的结果：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
export TE_PARALLEL_COMPILER=1 MAX_COMPILE_CORE_NUMBER=1
cd ~/Ascend310B/samples/chapter5
python check_mindspore_env.py
```

脚本输出解释器、模块版本、导入路径与设备判定，并写入 `outputs/env-report.json`。设备预检以FP16加法得到 `[2.0, 4.0]` 为通过条件；FP32结果单独记录，用于后续算子实验。CANN 8.0.0的双板复测使用Python 3.9.25、MindSpore 2.4.10和独立的Lite 2.4.1 wheel。下表保留早期实验环境。 [MindSpore Lite 2.4.1下载](https://www.mindspore.cn/lite/docs/zh-CN/r2.4.1/use/downloads.html)

**表4　MindSpore板端环境核验结果**

| 项目 | 实测值 |
| --- | --- |
| 解释器 | Python `3.9.2`，`/usr/local/miniconda3/bin/python` |
| CANN | `8.0.0`（`runtime`/`toolkit`/`opp` 均为 `7.6.0.1.220:8.0.0`） |
| MindSpore | `2.4.10`，从用户site `~/.local/lib/python3.9/site-packages` 加载 |
| MindSpore Lite | `2.2.11`，同样来自用户site |
| MindNLP | `0.4.1` |
| NumPy | `1.22.4` |
| Ascend设备加法探测 | `observed-pass` |

输出里**导入路径比版本号更重要**。同一个板上同时存在两个MindSpore是常见现象：本章这块板的conda `site-packages` 里存有另一个版本的 `dist-info`，实际生效的是用户site中的 `2.4.10`。只报告版本号而不报告路径，会让人误判究竟加载了哪一份。

同样重要的是选对解释器。这块板自带的 `python3` 是 `3.10.12`，其中没有MindSpore；直接用 `python3` 运行样例会在导入阶段就失败。运行前用 `which python` 与脚本打印的 `python_executable` 交叉确认。

### 版本与导入顺序的三个陷阱 {#src-book-chapter5-h8}

**表5　环境和导入问题排查**

| 现象 | 真实原因 | 正确处理 |
| --- | --- | --- |
| 设置 `PYTHONNOUSERSITE=1` 后 `mindnlp` 找不到 | 已验证的wheel装在用户site，被隔离掉 | 对比隔离环境与实际启动环境，不要直接把隔离结果当作缺失 |
| `undefined symbol` | 同一进程混用不同版本的MindSpore与MindSpore Lite | 两个运行时分开进程验证，不要靠导入顺序“修好” |
| 导入成功但执行崩溃 | 只验证了Python层，未验证Ascend图执行 | 用最小算子或最小图做板端smoke，再扩大范围 |

`Ascend 310B4 / 8T` 已验证从用户site导入MindNLP `0.4.1`。`Ascend 310B1 / 20T` 已用MindSpore `2.4.10` 和MindNLP `0.4.1` 通过本章的环境检查。遇到导入失败时，先检查Python的包搜索路径和Ascend软件包版本。板型与软件环境需要分别验证。

## 张量、数据类型与设备上下文 {#src-book-chapter5-h9}

MindSpore的核心数据结构是 `Tensor`。它和NumPy数组的差别不在于“能不能存数据”，而在于**数据放在哪里、图如何追踪它**。设备上下文由 `set_context` 设定，**必须在创建张量之前调用**：

```python
import mindspore as ms
from mindspore import Tensor, ops

ms.set_context(mode=ms.PYNATIVE_MODE, device_target="Ascend", device_id=0)

a = Tensor([[1.0, 2.0], [3.0, 4.0]], ms.float16)
print(ops.matmul(a, a).asnumpy())
```

这段代码使用的是当前CANN 8.0.0环境中的FP16矩阵乘路径。把dtype换成 `ms.float32` 并取回结果时，原生 `ops.matmul` 会返回以下错误：

```text
RuntimeError: aclnnMatmulGetWorkspaceSize call failed
EZ1001: ... Self dtype DT_FLOAT or mat2 dtype DT_FLOAT not support under keep type mode.
```

对本节的小矩阵，也可以在Ascend上保留FP32，对每个输出项做逐元素乘法和归约。

```python
a = Tensor([[1.0, 2.0], [3.0, 4.0]], ms.float32)
products = ops.expand_dims(a, -1) * ops.expand_dims(a, 0)
print(ops.sum(products, dim=1).asnumpy())
```

这个写法会形成形状为 `[M, K, N]` 的中间张量，适合本节的小矩阵。矩阵较大时，可选用本节的FP16矩阵乘路径。激活板端环境后，在 `samples/chapter5` 运行：

```bash
python 01_tensor_ops.py
```

**表6　张量算子核验方法**

| 检查项 | 如何核对 |
| --- | --- |
| Ascend FP32加法 | 取回数值，核对输出类型为FP32 |
| Ascend原生FP32矩阵乘 | 若出现 `EZ1001`，用下面的逐元素路径完成本节的小矩阵练习 |
| Ascend FP16矩阵乘 | 核对结果 `[[7.0, 10.0], [15.0, 22.0]]`，与CPU基准的绝对误差在 `1e-2` 内 |
| Ascend FP32逐元素乘法与归约 | 核对输出保持FP32，与CPU基准的绝对误差在 `1e-5` 内 |
| CPU FP32矩阵乘 | 用同一组输入生成数值基准 |

用 `.asnumpy()` 将结果同步到主机后，再核对数值和类型。只查看 `value.shape` 时，设备上的计算可能尚未完成，原生 `ops.matmul` 的错误也可能要到取值时才出现。

其余要点：

- 显式指定 `Tensor` 的dtype，并按具体算子检查FP32和FP16的可执行范围；
- `.asnumpy()` 会同步并拷贝结果，适合本节的数值核验；
- 逐元素算子（如 `add`）与矩阵算子的dtype支持范围不同，不要用一个算子的通过结果推断另一个算子。

`Parameter` 是会被优化器更新的张量，`Tensor` 默认不是。这个区分在第5.8节训练循环中会直接影响“为什么梯度算了但权重没变”。

## 用Cell与ops构建网络 {#src-book-chapter5-h10}

### 最小可运行的网络定义 {#src-book-chapter5-h11}

`nn.Cell` 相当于PyTorch的 `nn.Module`：用 `__init__` 声明子模块，用 `construct` 定义前向计算。下面这个网络在本板上是 `observed-pass`：

```python
import numpy as np
import mindspore as ms
from mindspore import Tensor, nn, ops


class Fp16Linear(nn.Cell):
    """本板可用的最小线性层：显式 fp16 参数，矩阵乘走 ops.matmul。"""

    def __init__(self, in_dim: int, out_dim: int, seed: int = 0):
        super().__init__()
        rng = np.random.default_rng(seed)
        weight = rng.normal(scale=0.1, size=(in_dim, out_dim)).astype(np.float16)
        self.weight = ms.Parameter(Tensor(weight, ms.float16), name="weight")
        self.bias = ms.Parameter(Tensor(np.zeros((out_dim,), np.float16), ms.float16), name="bias")

    def construct(self, x):
        return ops.matmul(x, self.weight) + self.bias


net = nn.SequentialCell([Fp16Linear(4, 8, seed=1), nn.ReLU(), Fp16Linear(8, 1, seed=2)])
output = net(Tensor(np.ones((1, 4), np.float16), ms.float16))
print(output.shape, output.asnumpy())
```

对照写法 `nn.Dense(4, 8)` 由框架托管权重、代码更短，但在本板上让参数保持 `fp32` 时，同一次前向会在取回数值时被 `EZ1001` 拒绝。`samples/chapter5/02_cell_network.py` 用独立子进程记录的对照结果：

**表7　MindSpore最小网络的运行结果**

| 写法 | 结果 | 证据等级 |
| --- | --- | --- |
| 显式 `fp16` 参数 + `ops.matmul` 的两层网络 | 前向通过，输出形状 `[1, 1]` | `observed-pass` |
| `nn.Dense`，`fp32` 输入，取回数值 | `aclnnMmGetWorkspaceSize` / `EZ1001` | `observed-fail` |
| `Dense→ReLU→Dense`，`fp32` 输入，取回数值 | `EZ1001` | `observed-fail` |
| `nn.Dense(4, 2).to_float(ms.float16)` | 多次运行结局不一致：正常返回 / `SIGSEGV`（`-11`）/ 超时不返回 | `observed-fail` + `blocked` |

因此 `to_float(ms.float16)` 这类“让框架自动转换精度”的写法在本板上不可靠：同一段代码在多次运行中分别出现过正常返回、打印结果后以 `SIGSEGV`（返回码 `-11`）结束、以及超过 `120 s` 探测预算仍不返回三种结局。出现概率性进程级崩溃的写法不能作为交付路径，可靠做法是把dtype写进参数和输入本身。

这些探测都在独立子进程里执行，而且必须在父进程建立Ascend上下文**之前**完成。实测发现：父进程已经在跑Ascend算子时再启动子进程做设备计算，子进程会长期不返回（超过120 s探测预算），失败现象从“报 `EZ1001`”退化为“没有回包”。这不是算子本身变慢，而是同一个进程在持有设备上下文时又去启动第二个设备进程带来的竞争。把探测前置之后结论重新变得可重复。

与PyTorch的三处差异值得写在代码旁：

**表8　MindSpore与PyTorch网络定义对照**

| 项目 | MindSpore | PyTorch |
| --- | --- | --- |
| 前向方法名 | `construct` | `forward` |
| 全连接层 | `nn.Dense` | `nn.Linear` |
| 常用运算 | `mindspore.ops` | `torch.*` |

`construct` 这个名字不是风格问题：静态图模式下它被当作计算图入口处理，名字写错会导致子模块在图里被静默忽略。

### 什么时候用ops，什么时候用Cell {#src-book-chapter5-h12}

`ops` 是不可训练的函数式算子，`Cell` 是可持有参数、可组合的模块。经验规则：

- 无参数、纯计算（激活、矩阵乘、归一化函数）用 `ops`；
- 有参数、需要被优化器发现（`Dense`、`Conv2d`、自定义带权重层）用 `Cell` 子类。

自定义算子属于第7章的内容。本章只强调边界：**图模式下Python的控制流和副作用不会按普通脚本执行**，所以不要把“打印调试信息”当成确认算子执行顺序的手段。

## 数据集与预处理 {#src-book-chapter5-h13}

### GeneratorDataset的组织方式 {#src-book-chapter5-h14}

MindSpore的数据管道由 `Dataset` 对象组合而成。一个可复现的最小例子是：先用Python生成器描述单样本，再映射出规范化后的样本，最后批处理。

```python
import numpy as np
from mindspore.dataset import GeneratorDataset


def gen():
    rng = np.random.default_rng(0)
    for _ in range(64):
        vector = rng.normal(size=(4,)).astype(np.float32)
        yield vector, np.asarray([vector.sum()], dtype=np.float32)


def normalize(vector):
    return ((vector - np.float32(0.5)) / np.float32(2.0)).astype(np.float32)


dataset = (
    GeneratorDataset(gen(), column_names=["x", "y"], num_parallel_workers=1)
    .map(
        operations=normalize,
        input_columns=["x"],
        output_columns=["x"],
        num_parallel_workers=1,
        python_multiprocessing=False,
    )
    .batch(8, drop_remainder=True)
)
```

运行 `samples/chapter5/03_dataset_pipeline.py`，将64个样本按每批8个分组，应得到8个批次。每个样本有4个特征，因此每批数据的形状为 `[8, 4]`。使用相同的随机种子重建数据集，两次取出的第一批数据应完全一致。

要点：

- 随机源显式固定（`default_rng(0)`），否则两次实验的loss曲线不可比较；
- `map` 应返回显式指定数据类型的NumPy数组或 `Tensor`。标量先封装成单元素数组。若提示无法确定数据类型，先检查映射函数的返回值，完整报错见本章故障对照表。
- `map` 中的函数在数据管道进程/线程中执行，**不要在里面访问设备上下文**；
- `batch` 之后张量形状固定，这对静态图编译很重要。

### 数据管道与设备内存的关系 {#src-book-chapter5-h15}

数据预处理放在主机侧还是设备侧，会改变吞吐而不改变正确性。判断顺序是：

1. 先确认数据读取不是瓶颈（否则优化算子没有意义）；
2. 再确认预处理是否占满CPU；
3. 最后才考虑把resize、归一化下沉到 AIPP/DVPP——这条路径在第6章和第8章展开。

在没有测量前不要假设“预处理一定慢”。第8章的全部优化方法都建立在先测量之上。

## 静态图与函数式编程 {#src-book-chapter5-h16}

### 两种执行模式 {#src-book-chapter5-h17}

**表9　MindSpore两种执行模式**

| 模式 | 设置方式 | 特点 | 适用场景 |
| --- | --- | --- | --- |
| 动态图（PyNative） | `ms.set_context(mode=ms.PYNATIVE_MODE)` | 逐行执行，调试方便 | 开发调试、定位错误 |
| 静态图（Graph） | `ms.set_context(mode=ms.GRAPH_MODE)` | 先构图再执行，可整体优化 | 训练与推理性能 |

推荐的工程顺序是**先在PyNative下调通，再切Graph验证**。直接写Graph模式会让语法错误、shape错误和设备错误混在一起。

### 把函数编译成图 {#src-book-chapter5-h18}

`ms.jit` 可以把单个函数编译成可复用的图：

```python
import mindspore as ms


@ms.jit
def scaled_add(a, b, scale: float = 2.0):
    return (a + b) * scale
```

图模式下有三个必须遵守的约束：

1. **不要依赖Python副作用**（修改全局列表、打印计数）来观察执行；
2. **避免随输入变化的结构**（在 `if` 中依据张量值改变网络结构）；
3. **shape尽量稳定**，动态shape会给图编译带来额外成本。

违反这些约束的表现通常不是清晰的报错，而是“结果和PyNative不一致”。因此PyNative与Graph的结果对比应当作为固定验证项。

`samples/chapter5/04_graph_mode.py` 用同一段计算在两种模式下各跑一次：

```bash
python 04_graph_mode.py --mode pynative
python 04_graph_mode.py --mode graph
```

如需限制此实验的设备内存，为命令加上 `--max-device-memory 2GB`。两板均用此限额
运行了PyNative与Graph对照。

两种模式下 `@ms.jit` 编译函数与普通函数都返回 `13.0`（`observed-pass`）。运行结果分别写入 `outputs/04_graph_mode_pynative.json` 与 `outputs/04_graph_mode_graph.json`。

`ms.jit` 编译时需要读取源文件。通过 `python -c` 传入临时代码可能出现以下提示。

```text
Mindspore can not compile temporary source code in terminal
```

请把带有 `@ms.jit` 的函数和调用代码保存为Python文件，再运行该文件。

## 自动微分、优化器与训练循环 {#src-book-chapter5-h19}

### 损失函数与梯度函数 {#src-book-chapter5-h20}

MindSpore的函数式微分接口是 `value_and_grad`：给定前向函数，返回（损失值，梯度）。

```python
import mindspore as ms
from mindspore import ops


def make_grad_fn(net):
    def forward_fn(data, target):
        return ops.mse_loss(net(data), target)

    # grad_position=None：不对输入求梯度
    # weights=net.trainable_params()：明确指定要被更新的参数
    return ms.value_and_grad(forward_fn, None, net.trainable_params())


loss, grads = make_grad_fn(net)(x, y)
optimizer(grads)
```

上面这种 `grad_position=None` + `weights=net.trainable_params()` 的写法是样例实际验证过的形式：前者表示不返回对输入的梯度，后者明确告诉框架要更新哪些参数。参数列表写错不会立刻报错，只会表现为“梯度算了但权重没变”，所以训练之后一定要检查loss是否真的下降。

### 一个完整的训练骨架 {#src-book-chapter5-h21}

```python
import mindspore as ms
from mindspore import nn, ops

from chapter5_models import Fp16Linear, make_linear_dataset

ms.set_context(mode=ms.PYNATIVE_MODE, device_target="Ascend", device_id=0)
x, y = make_linear_dataset(samples=32, seed=0)
model = Fp16Linear(in_dim=4, out_dim=1, seed=1)
weights = model.trainable_params()
optimizer = nn.Adam(weights, learning_rate=0.05)


def forward_fn(data, target):
    return ops.mse_loss(model(data), target)


grad_fn = ms.value_and_grad(forward_fn, grad_position=None, weights=weights)
model.set_train(True)
for step in range(200):
    loss, grads = grad_fn(x, y)
    optimizer(grads)
    if step in (0, 199):
        print(f"step {step}: loss={float(loss.asnumpy()):.6f}")
```

需要记住的三点：

- `model.set_train(True)` 与 `model.set_train(False)` 会切换dropout、batch norm等层的行为，**推理前必须显式关闭**；
- `model.trainable_params()` 决定优化器能看到哪些参数，漏掉的层不会更新；
- 每次取loss都用 `.asnumpy()` 会引入设备同步，训练循环里建议按step累积后统一取出。

### 在开发板上核验训练 {#mindspore-board-training}

`samples/chapter5/05_autograd_train.py` 用 `Fp16Linear` + `nn.Adam` 跑固定种子的合成线性回归，不需要下载任何权重：

```bash
python 05_autograd_train.py --steps 200 --lr 0.05 --skip-fp32-probe
```

比较第一步和最后一步的loss。使用本节固定的输入和随机种子运行200步时，训练应使loss下降。若两者接近，先核对 `value_and_grad` 求导的权重和优化器接收的参数是否一致。

去掉 `--skip-fp32-probe` 可在正式训练前额外探测FP32梯度。脚本把 `nn.Dense` 的FP32参数送进 `value_and_grad` 时，多次探测都以 `EZ1001` 结束（`observed-fail`）。错误内容如下：

```text
The soc version does not support bf16 / fp32 for calculations
```

也出现过超过 `120 s` 探测预算没有回包的情况（`blocked`）。当前教材的训练入口显式使用已通过复测的FP16路径。

## 保存与加载：CKPT与MindIR {#src-book-chapter5-h22}

### 两种文件解决两个问题 {#src-book-chapter5-h23}

**表10　模型文件格式与用途**

| 格式 | 内容 | 用途 |
| --- | --- | --- |
| CKPT | 参数字典 | 继续训练、微调 |
| MindIR | 计算图 + 参数 | 跨环境推理交付 |

```python
import numpy as np
import mindspore as ms
from mindspore import Tensor

# net 与 reloaded 都是 5.5 节验证过的 Fp16Linear 网络
ms.save_checkpoint(net, "outputs/chapter5_linear.ckpt")

params = ms.load_checkpoint("outputs/chapter5_linear.ckpt")
ms.load_param_into_net(reloaded, params)

ms.export(
    net,
    Tensor(np.zeros((1, 4), np.float16), ms.float16),
    file_name="outputs/chapter5_linear",
    file_format="MINDIR",
)
```

`samples/chapter5/06_checkpoint_mindir.py` 在本板上的实测结果：

**表11　模型导出工件实测**

| 工件 | 实测值 | 证据等级 |
| --- | --- | --- |
| CKPT | `60` 字节，`sha256: ca20a69f...` | `observed-pass` |
| CKPT重新加载后的数值对齐 | 最大绝对误差 `0.0` | `observed-pass` |
| MindIR | `2796` 字节，`sha256: 12ade3bb...` | `observed-pass` |

文件很小是正常的：它只是一个4×1的fp16线性层。体积小的好处是可以把“导出—校验—加载”三步完整放进教学样例，缺点是它无法代表真实模型的体积与算子复杂度。

导出的MindIR版本由框架版本决定，这一点在第5.10节会直接决定端侧推理能否加载。

### 交付前的最小检查清单 {#src-book-chapter5-h24}

1. CKPT或MindIR的文件名、字节数与SHA-256已记录；
2. 导出使用的dtype、batch size与输入形状已记录；
3. 加载后做过一次数值对齐（同一输入下框架输出与文件输出一致）；
4. 说明该文件是在哪块板、哪个CANN版本下验证的。

第4条不是形式主义。本仓库的验收记录里，同一模型在不同板卡上出现过完全不同的结论，缺少硬件与版本标注的“已通过”无法复用。

## MindSpore Lite与端侧推理 {#src-book-chapter5-h25}

### Lite是独立运行时 {#src-book-chapter5-h26}

`mindspore_lite` 不是 `mindspore` 的简化API，而是**另一个运行时**：它有自己的wheel、自己的模型格式要求、自己的Ascend后端实现。两者混装在同一进程里，最容易出现的症状是符号解析失败。

Lite的推理流程通常是：

```python
import mindspore_lite as mslite

context = mslite.Context()
context.target = ["ascend"]
context.ascend.device_id = 0

model = mslite.Model()
model.build_from_file("model.mindir", mslite.ModelType.MINDIR, context)
outputs = model.predict([input_tensor])
```

### 在310B上校验Lite推理 {#src-book-chapter5-h27}

使用CANN 8.0.0和Lite 2.4.1时，先在 `samples/chapter5` 导出本章的MindIR，再用下列命令分别在CPU和Ascend子进程中构图和预测：

```bash
python 06_checkpoint_mindir.py
python 07_lite_inference.py --cann8-load-fe --predict
```

`--cann8-load-fe` 指定在Ascend子进程构图前加载当前Toolkit自带的 `libfe.so`。`--predict` 给两个后端传入相同的 `[1, 4]` 输入。

打开 `outputs/07_lite_inference.json`，先检查 `cpu_probe` 和 `ascend_probe` 是否都完成了预测。若其中一项未完成，先排查对应后端的加载和推理过程。

两端都完成预测后，再检查 `numeric_match` 是否为 `true`。本例两个标量输出的绝对误差应在 `1e-3` 内。

**表12　Lite推理排查顺序**

| 遇到的情况 | 检查步骤 |
| --- | --- |
| CPU构图报 `maximum mind ir version: 1` | 核对导出文件的MindIR格式版本与当前Lite支持的版本 |
| CPU可以加载，Ascend在 `build_from_file` 收到 `SIGSEGV` | 查看 `ascend_probe` 的失败阶段和退出码。若使用本节的CANN 8.0.0与Lite 2.4.1，确认命令带有 `--cann8-load-fe` 后再试 |
| 两个后端都能构图 | 执行 `--predict` 并比较输出。若需要核对实际的NPU执行路径，在 `msprof` 的 `op_summary` 中检查设备上的 `MatMulV2` 任务 |

## MindNLP与大模型加载 {#src-book-chapter5-h28}

本节是本章唯一引用 `Ascend 310B1 / 20T` 板数据的部分。`samples/chapter5/` 的样例不下载、不加载任何大模型权重，8T板上也没有运行过这一节的模型；本节用于说明“框架能跑通”与“某个模型能否加载”是两件事。

### MindNLP的定位 {#src-book-chapter5-h29}

MindNLP在MindSpore之上提供Transformer类模型实现、分词器和权重加载器。工程上有两个直接后果：

- **模型能否加载取决于MindNLP版本的loader覆盖范围**。某个新模型架构没有对应loader时，这不是硬件问题，而是软件覆盖问题；
- 权重来源（Hugging Face Safetensors、Modelers等）会带来不同的可复现性要求，例如revision能否固定、哈希能否锁定。

### 20T板上的候选模型实测 {#src-book-chapter5-h30}

判断一个模型能否用于对话，要分开看三个环节。先核对权重文件，再加载模型，最后发送请求并检查生成的文本。服务能返回模型列表，只能说明查询接口可用。表13中的Qwen2.5-0.5B就通过了查询，却在首次生成时崩溃。

表13的结果来自Ascend 310B1（20T），使用CANN 8.0.0、Python 3.9.2、MindSpore 2.4.10和MindNLP 0.4.1。测试沿用了板上已有的 `base` 环境，未增删或升级软件包。该环境的依赖可能与本书的 `ascend` 环境不同，表中结果只适用于这里列出的组合。

**表13　20T候选模型试验结果**

| 模型 | 已完成的步骤 | 生成结果或未能继续的原因 |
| --- | --- | --- |
| Qwen1.5-0.5B-Chat | 健康检查、模型查询、JSON响应、SSE流式响应和短对话协议测试均通过 | 能完成短对话，回答质量仍需人工评估 |
| TinyLlama-1.1B | 权重校验与模型加载通过 | 生成32个词元时出现替换字符 `U+FFFD`，长输出超时 |
| DeepSeek-R1-Distill-Qwen-1.5B | 权重校验与模型加载通过 | 首次生成时，TBE在 `task_distribute` 阶段崩溃 |
| Qwen2.5-0.5B | 权重校验、加载、健康检查与模型查询通过 | 首次请求生成JSON响应时崩溃 |
| Qwen2.5-1.5B | 短输出测试通过 | 请求生成32个词元时超时，随后TBE崩溃 |
| Qwen3-0.6B / Qwen3-1.7B | 检查了模型加载接口 | 当前MindNLP版本缺少对应的加载器，未下载权重 |
| MiniCPM3-4B | 找到了模型专用类 | 官方来源指向会变化的 `main` 分支，未能固定权重版本 |

只有Qwen1.5-0.5B-Chat取得了可供比较的端到端数据。首个词元的响应时间中位数为655.5 ms，总耗时中位数为1295.4 ms，生成速度约为1.544个词元每秒。其余模型缺少同条件下的完整数据，无法据此排列性能高低。

定位问题时，先找出中断发生在哪一步。Qwen3在检查加载接口时就已停止，尚未验证设备上的推理能力。多个模型在生成阶段崩溃时，应先核对MindSpore、MindNLP与CANN的版本搭配，再用相同输入复测。

下载权重时可以通过 `HF_ENDPOINT` 指定镜像。本书使用 `https://hf-mirror.com`。切换镜像后仍要核对版本和SHA-256校验值。测试时只保留一个模型工作进程，避免多个模型同时占用设备内存。

## 如何判断模型是否在310B上正确运行 {#src-book-chapter5-h31}

### 核对运行环境与计算结果 {#src-book-chapter5-h32}

1. **区分设备型号。** 8T板使用Ascend 310B4，20T板使用Ascend 310B1。分别记录两块板的测量结果，性能数据不能合并或按算力比例换算。
2. **说明环境差异。** 安装、升级或删除软件包前，先保存依赖清单和版本号。如果沿用已有的 `base` 环境，应注明这一点，方便读者判断结果能否在新环境中复现。
3. **区分未执行与执行失败。** 缺少加载器时，推理尚未开始。生成过程中出现内存不足，则要保留报错信息和当时的输入长度。两种情况都应保留原始日志。切换到CPU或云端得到的结果不能证明板上的NPU已完成推理。
4. **检查实际输出。** 如5.4节的对照实验所示，只打印张量形状可能掩盖计算错误。应取回输出并与参考值比较。输出保存为文件时，还要记录文件哈希值和数值差异。

### 一次实验应留存的内容 {#src-book-chapter5-h33}

**表14　实验记录应保留的内容**

| 项目 | 具体内容 |
| --- | --- |
| 硬件与软件 | 板卡型号、算力档位、CANN/驱动/固件、Python、MindSpore、MindNLP |
| 工件 | 权重/模型文件名、字节数、SHA-256、revision |
| 命令 | 完整启动或加载命令、工作目录、环境变量 |
| 结果 | health/models/协议结果、首token与总耗时、吞吐、异常退出码 |
| 判定 | 每条结果标注 `observed-pass` / `observed-fail` / `blocked` / `not-run` |
| 路径 | 相对于样例目录的报告路径 |

只有这六项齐全，结论才能被下一个人复现；否则它只是一次性的观察。

### 查看本章的样例报告 {#mindspore-board-records}

**表15　样例报告的位置**

| 记录 | 路径 |
| --- | --- |
| 全量样例运行汇总 | `samples/chapter5/outputs/board-run-<时间戳>.json` |
| 板端环境快照 | `samples/chapter5/outputs/board-env-<时间戳>.json` |
| 各样例报告 | `samples/chapter5/outputs/*.json` |

从样例运行汇总中核对各项的退出码与 `RESULT.status`。全量入口只有在每项退出码为0且判定为 `pass` 时才通过。再用环境快照确认版本组合。

## 常见错误与排查 {#src-book-chapter5-h34}

**表16　MindSpore常见错误排查**

| 症状 | 可能原因 | 处理方式 |
| --- | --- | --- |
| `import mindspore` 成功但执行报设备错误 | 未source CANN环境 | 在同一shell中先激活CANN，再启动进程 |
| `EZ1001 ... not support under keep type mode` | 矩阵计算传入了 `fp32`/`bf16` | 把参数与输入显式改成 `fp16`，不要依赖自动转换 |
| 只打印shape显示成功，实际取不到结果 | 只做了形状检查，没有物化计算结果 | 用 `.asnumpy()` 取回数值，再判断该算子是否真的执行 |
| 子进程探测长时间不返回 | 父进程已经建立Ascend上下文并占用设备 | 把设备探测放到父进程初始化之前，或让父进程完全不做设备计算 |
| `Failed to create tensor from numpy array, data type is unknown` | `map` 返回了未定型的numpy标量 | 返回显式dtype的数组，标量包成单元素数组 |
| `mindnlp` 导入失败 | 用户site被 `PYTHONNOUSERSITE=1` 隔离 | 对比隔离与实际启动环境，确认实际加载路径 |
| `undefined symbol` | 同一进程混用不同版本运行时 | 全量MindSpore与Lite分开进程验证 |
| 图模式结果与PyNative不一致 | 依赖了Python副作用或动态结构 | 把状态移出图，稳定shape，再用最小用例二分 |
| `value_and_grad` 梯度为空或权重不变 | `grad_position`/`weights` 写错，参数未纳入 `trainable_params()` | 明确指定 `weights=net.trainable_params()`，并检查loss是否下降 |
| 生成阶段进程消失 | TBE `task_distribute` 崩溃 | 保留日志与退出码，按 `blocked` 记录，先研究版本配套 |
| 设备内存分配失败 | 模型或批过大、多个worker并存 | 降低batch/序列长度，保持单一活动worker |
| Lite报 `maximum mind ir version: 1` | MindIR版本高于当前Lite支持的版本 | 换版本配套，而不是重试同一文件；先用CPU后端确认工件 |
| `to_float(ms.float16)` 进程随机消失 | Ascend上该自动转换路径不可靠 | 在参数与输入上显式指定 `fp16`，不要使用 `to_float` 作为交付路径 |

排查顺序建议固定为：**先确认运行时环境 $\to$ 再确认工件完整性 $\to$ 再确认框架加载 $\to$ 最后才是图执行与性能**。跳步会让不同层的问题混在一起。

## 小结 {#src-book-chapter5-h35}

本章的核心结论可以压缩成八句话：

1. MindSpore处在CANN之上、用户代码之下，它把算子图交给CANN图引擎与运行时执行；
2. 全量MindSpore与MindSpore Lite是两个独立运行时，版本与ABI不可混用；
3. 网络用 `nn.Cell` 与 `construct` 定义，训练用 `value_and_grad` 与优化器组织；本板可用路径是**显式fp16参数与输入**，`nn.Dense` 的fp32前向与梯度路径被 `EZ1001` 拒绝；
4. `.asnumpy()` 既是同步点，也是执行证据：只报shape会在本板上产生假阳性；
5. CKPT用于继续训练，MindIR用于交付，两者都要留存哈希与对齐结果（本板实测CKPT `60` 字节、对齐误差 `0.0`，MindIR `2796` 字节）；
6. 分别检查MindIR格式、Ascend构图和数值预测。Lite 2.2.11的历史实验停在格式校验。CANN 8.0.0与Lite 2.4.1使用本节的编译插件加载参数验证Ascend预测；
7. MindNLP决定大模型能否加载，其loader覆盖范围随版本变化，缺失属于软件边界；
8. 所有板端结论必须带硬件档位、版本组合与证据等级，`blocked` 不等于 `unsupported`。

## 实践任务 {#src-book-chapter5-h36}

1. **环境核验**：运行 `samples/chapter5/check_mindspore_env.py`，记录解释器路径、各模块版本与导入路径、CANN版本，整理成一页环境记录。
2. **dtype边界**：运行 `01_tensor_ops.py`，然后把矩阵乘的dtype从 `fp16` 改成 `fp32`，分别用“只打印shape”和“`.asnumpy()` 取数值”两种方式判断，记录两次结论的差异。
3. **最小网络**：用 `chapter5_models.py` 里的 `Fp16Linear` 搭一个二分类模型，在PyNative与Graph模式下各训练一次，比较loss曲线是否一致。
4. **数据处理**：在 `03_dataset_pipeline.py` 的 `map` 里故意返回一个未定型的numpy标量，确认错误发生在数据管道阶段而不是图执行阶段，然后改回显式dtype。
5. **训练与导出**：运行 `05_autograd_train.py` 与 `06_checkpoint_mindir.py`，记录loss起止值、耗时、文件字节数与SHA-256，并做一次重新加载后的数值对齐。
6. **边界记录**：运行 `07_lite_inference.py`，把CPU与Ascend两个后端的结论分别记录，并说明阻断发生在格式版本层还是图构建层。

完成这些任务后，读者应能独立判断一次MindSpore失败发生在软件的哪一层，并按第5.12节的格式留下可复现的证据。
