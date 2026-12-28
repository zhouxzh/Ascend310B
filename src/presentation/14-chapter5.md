---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "第5章：MindSpore应用开发"
---

<!-- _class: cover -->

# 第5章：MindSpore应用开发

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从 Tensor 与 Cell 到 MindIR 交付边界



<!--
从张量乘法开始，追踪参数怎样参与训练、保存和重新加载。
-->

---

<!-- header: "第5章：MindSpore应用开发　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 区分 MindSpore、MindSpore Lite、MindNLP 与 CANN
- 用 Tensor、Cell 与 ops 建最小网络
- 完成训练、CKPT 与 MindIR 保存
- 核对 MindIR 格式与 Lite 运行时版本

> 本讲步骤：认识运行时 → 训练 → 保存模型 → 检查端侧加载


<!--
从一个线性层出发，比较训练保存和部署推理分别需要什么。
-->

---

<!-- header: "第5章：MindSpore应用开发　›　**MindSpore 运行环境**" -->


<!-- _class: section -->

# 01

## 运行时与张量

---

<!-- _class: center -->

## “MindSpore”不是单一运行时

| 组件 | 职责 | 不能混淆的对象 |
|---|---|---|
| MindSpore | 张量、自动微分、训练与图执行 | CANN、MindSpore Lite |
| MindSpore Lite | 独立端侧推理运行时 | 全量 MindSpore |
| MindNLP | MindSpore 上的 NLP 模型与加载器 | MindSpore 核心包 |
| CANN/驱动/固件 | 算子编译、运行时与设备访问 | 由不同安装包提供 |

四个组件各有版本和 ABI。一个组件导入成功，不能证明另一组件的执行路径可用。


<!--
先拆词再写代码。全量 MindSpore 与 Lite 是两个运行时；MindNLP 是上层模型与加载器，不是设备运行时。
-->

---

<!-- _class: visual -->

## MindSpore 把图交给 CANN，而不是直接驱动寄存器

![MindSpore 与 Ascend 310B 软件栈关系图](../book/img5/mindspore_ascend_stack.png)


<!--
从上向下看用户代码、MindSpore、MindIR/算子图、CANN、驱动固件和硬件。图编译失败与 ACL 初始化失败属于不同层。
-->

---

<!-- _class: center -->

## 同一段程序为什么会导入不同的包？

<div class="split lesson"><div><h3>解释器</h3><p>查看 sys.executable，确认脚本和终端使用同一环境。</p><p>用该解释器运行包管理命令。</p></div><div><h3>运行时</h3><p>查看 mindspore.__file__ 和版本号。</p><p>在独立进程中检查 Lite 的导入位置。</p></div></div>

> 如果终端运行正常而服务启动失败，应比较哪些路径？


<!--
核对启动脚本、解释器、用户包搜索路径以及动态库环境。
-->

---

<!-- header: "第5章：MindSpore应用开发　›　**张量、网络与数据管道**" -->

## Tensor 的结果必须以取回数值为准

```python
import mindspore as ms
from mindspore import Tensor, ops
ms.set_context(mode=ms.PYNATIVE_MODE, device_target="Ascend", device_id=0)
a = Tensor([[1.0, 2.0], [3.0, 4.0]], ms.float16)
print(ops.matmul(a, a).asnumpy())
```


先手算第一行。左上角为 1 × 1 + 2 × 3 = 7，右上角为 1 × 2 + 2 × 4 = 10。

<!--
输出第二行为 15 和 22。对照形状和实际值，再检查运行设备。
-->

---

## Cell 管参数，ops 管无状态计算

```python
class Fp16Linear(nn.Cell):
    def __init__(self, in_dim, out_dim):
        super().__init__()
        self.weight = ms.Parameter(Tensor(np.ones((in_dim, out_dim), np.float16), ms.float16))
        self.bias = ms.Parameter(Tensor(np.zeros((out_dim,), np.float16), ms.float16))

    def construct(self, x):
        return ops.matmul(x, self.weight) + self.bias
```


<!--
先在构造函数中圈出两个可训练参数，再沿 construct 找到矩阵乘法。
-->

---

<!-- _class: center -->

## 手算一次线性层的输出

<div class="split lesson"><div><h3>输入与权重</h3><p>设 x = [2, 3]，权重矩阵有两行，分别为 [1, 0]、[0, 2]。</p><p>偏置 b = [1, −1]。</p></div><div><h3>先乘再加</h3><p>矩阵乘法得到 [2, 6]。</p><p>逐项加上偏置，输出为 [3, 5]。</p></div></div>

> 如果输入换成两个样本，权重形状和输出形状各是什么？


<!--
权重仍为 2 × 2，输出为 2 × 2。请学生指出权重、偏置和输入分别在哪里定义。
-->

---

<!-- _class: center -->

## 数据管道先保证可复现

| 阶段 | 本课样例 | 验证信号 |
|---|---|---|
| 生成 | Python 生成固定种子样本 | 同种子首批一致 |
| 映射 | 显式 dtype 与形状 | 不产生 unknown type |
| 批处理 | `batch=8` | 64 个样本得到 8 个批次 |
| 图输入 | 固定批形状 | 批形状 `[8, 4]` |

`map` 返回未定型标量会在数据管道阶段失败。不要在这个阶段访问设备上下文。


<!--
数据管道的错误归数据管道，不要归 NPU。固定随机源、dtype 和批次形状，才有可比较的训练曲线。
-->

---

<!-- header: "第5章：MindSpore应用开发　›　**训练与参数保存**" -->


<!-- _class: section -->

# 02

## 训练、保存与端侧边界

---

<!-- _class: center -->

## 先在 PyNative 调通，再切 Graph

| 模式 | 特点 | 本课用途 |
|---|---|---|
| PyNative | 逐行执行，便于定位 | 调通张量、网络和错误 |
| Graph | 先构图再执行 | 验证图模式一致性 |
| PyNative 与 Graph | 同一计算均返回 `13.0` | 两种模式结果一致 |
| 迁移顺序 | 先动态图，后静态图 | 避免错误混层 |

`ms.jit` 需要真实源码文件；图模式中不要依赖 Python 副作用或随张量值变化的控制流。


<!--
两种模式得到同一个结果，只能证明这段最小计算一致。图模式不等同于更快，本章没有做性能比较。
-->

---

<!-- _class: center -->

## 自动微分的关键是参数被优化器看见

- `value_and_grad` 同时返回损失与梯度。
- `weights=net.trainable_params()` 明确更新对象。
- `set_train(True/False)` 切换训练与推理状态。
- 保存更新前后的权重副本，逐项比较差异。
- 图模式与 PyNative 结果要做一致性对照。


<!--
重点解释参数可见性和 dtype。训练结果必须包含 loss 数值和退出状态，不能只看脚本是否启动。
-->

---

## 一步训练怎样改变权重？

用最简单的模型 ŷ = wx。令 x = 2，目标值 y = 6，初始权重 w = 1，损失为 (ŷ − y)²。

<div class="split lesson"><div><h3>前向与求导</h3><p>预测值为 2，损失为 16。</p><p>损失对 w 的导数为 2 × (2 − 6) × 2 = −16。</p></div><div><h3>梯度下降</h3><p>学习率取 0.1，更新后 w = 1 − 0.1 × (−16) = 2.6。</p><p>再次预测得到 5.2，损失变为 0.64。</p></div></div>

> 在计算完梯度之后，哪一次调用真正改变了参数？

<!-- 这里用普通梯度下降说明一次更新。Adam 的更新量还与历史梯度统计有关。 -->

---

## 把手算的四个步骤对应到代码

```python
def forward(x, y):
    return ops.mse_loss(net(x), y)

weights = net.trainable_params()
grad_fn = ms.value_and_grad(forward, None, weights)
loss, grads = grad_fn(x, y)
optimizer(grads)
```

`loss` 是更新前的损失。用同一组输入再次前向计算，并比较更新前后的权重。

<!-- 假定已构建网络和使用同一组参数的优化器。让学生分别找到预测、损失、求导和更新的位置。 -->

---

<!-- _class: center -->

## 怎样区分参数更新和模型泛化？

<div class="split lesson"><div><h3>看训练过程</h3><p>固定一小批数据，比较训练前后的损失。</p><p>检查目标参数的数值是否改变。</p></div><div><h3>看新样本</h3><p>留出训练未见的样本。</p><p>固定预处理和评价指标，比较训练前后的预测误差。</p></div></div>

> 训练误差很小，新样本误差很大，下一步检查什么？


<!--
对照数据划分、预处理和标签，排除输入差异后再讨论过拟合。
-->

---

<!-- header: "第5章：MindSpore应用开发　›　**端侧部署与验证**" -->

<!-- _class: center -->

## 恢复训练与部署推理，分别保存什么？

<div class="split lesson"><div><h3>CKPT</h3><p>主要保存参数。</p><p>重新建立对应网络，载入参数并核对名称、形状和数值。</p></div><div><h3>MindIR</h3><p>导出计算图与参数。</p><p>在目标运行时加载，使用同一输入比较输出。</p></div></div>

> 如需从上次中断处继续训练，还要恢复哪些状态？


<!--
根据训练过程检查优化器状态、步数、学习率调度和数据进度。
-->

---

## 保存参数后，如何验证模型能够恢复？

```python
path = "outputs/chapter5_linear.ckpt"
ms.save_checkpoint(net, path)
params = ms.load_checkpoint(path)
ms.load_param_into_net(reloaded, params)
net.set_train(False)
reloaded.set_train(False)
```

用相同结构创建 reloaded，检查是否有未加载的参数。再将同一个输入送入两个网络，比较输出形状与最大绝对误差。

<!-- 若要继续训练，还需考虑优化器状态与训练进度。导出 MindIR 时必须另外指定输入规格。 -->

---

<!-- _class: center -->

## 为什么能导入 Lite，却打不开 MindIR？

| 检查层 | 8T 记录 | 结论 |
|---|---|---|
| Lite 导入 | 2.2.11 可导入 | 运行时存在 |
| MindIR 版本 | MindSpore 2.4.10 导出 version 2 | 工件已生成 |
| CPU 后端 | 仅支持到 version 1 | 格式校验未通过 |
| Ascend 后端 | 同样停在格式校验 | 未进入后端 |

此例在读取文件格式时已停止。先核对导出端和读取端的版本。


<!--
让学生按加载顺序区分格式解析和后端执行。此处应先核对导出与读取版本。
-->

---

<!-- _class: center -->

## MindNLP 加载语言模型要经过哪些步骤？

<div class="split lesson"><div><h3>从配置到权重</h3><p>根据模型配置选择对应的网络类。</p><p>核对权重格式、参数形状与分词器。</p></div><div><h3>从输入到回答</h3><p>先用固定短句得到词元编号。</p><p>运行一次生成，解码后检查文本是否完整。</p></div></div>

> 网络类找不到时，程序是否已经执行了模型计算？


<!--
此时先检查加载器版本与模型类型。加载权重、生成首个词元和回答质量分别验证。
-->

---

<!-- _class: center -->

## 换一台设备后，先验证哪一步？

<div class="split lesson"><div><h3>继续训练</h3><p>恢复网络参数，核对参数名和形状。</p><p>如需延续原训练进度，还要恢复优化器状态。</p></div><div><h3>部署推理</h3><p>检查导出格式和目标运行时版本。</p><p>用同一输入对照导出前后的输出。</p></div></div>

> 同样的输入，导出前后第一名一致，还能怎样比较？


<!--
比较每个分量的差值、最大绝对误差和接近决策边界的样本。
-->

---

<!-- _class: center -->

## 排障顺序与课堂任务

1. 先确认解释器、CANN 与各运行时导入路径。
2. 用取回数值的最小张量确认设备执行。
3. 再验证数据管道、网络、图模式和梯度。
4. 导出 CKPT/MindIR，记录哈希；Lite 先过格式检查。
5. 用同一短句检查分词、生成和解码结果。


<!--
让每组选择一个失败位置，说清需要检查的输入和成功时应看到的结果。
-->
