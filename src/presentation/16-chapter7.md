---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "第7章：自定义算子开发"
---

<!-- _class: cover -->

# 第7章：自定义算子开发

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从 TBE DSL 表达式到 Ascend C 内核



<!--
以两次加法为例，先确定每个元素应该得到什么结果，再讨论数据如何搬运。
-->

---

<!-- header: "第7章：自定义算子开发　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 判断什么时候需要自定义算子
- 理解 TBE DSL 与 Ascend C 的分工
- 写出算子接口说明与最小验证骨架
- 区分编译、运行与硬件执行证据

> 本讲步骤：写接口说明 → 做TBE原型 → 检查AscendC运行


<!--
先区分计算表达式、分块策略和真正执行的代码。
-->

---

<!-- header: "第7章：自定义算子开发　›　**算子开发路线**" -->


<!-- _class: section -->

# 01

## 算子要求与 TBE DSL

---

<!-- _class: center -->

## 什么时候需要自定义算子

- CANN 算子库没有模型所需的算子。
- ATC 转换遇到不支持的算子或组合。
- 已有算子成为明确性能瓶颈。
- 后处理需要下沉到设备侧执行。

典型路径是先用 TBE DSL 快速验证功能，再决定是否用 Ascend C 重写热点。


<!--
自定义算子不是默认选项。先确认内置算子、图优化或模型改写不能解决问题，再承担编译、注册和验收成本。
-->

---

<!-- _class: center -->

## 310B 的计算单元与存储层次

- Cube Unit 承担矩阵乘法、卷积等高密度计算。
- Vector Unit 承担激活、归一化、池化和格式转换。
- Scalar Unit 负责控制流、地址计算与调度。
- Global Memory 经 L1 或 Unified Buffer 进入计算单元。
- MTE 负责多级缓冲之间的搬运、对齐与格式重排。


<!--
把“算力”拆成计算单元与数据搬运。很多算子瓶颈不是 Cube 算得慢，而是数据无法及时、安全地进入片上缓冲。
-->

---

<!-- _class: center -->

## TBE DSL 与 Ascend C 的分工

| 维度 | TBE DSL | Ascend C |
|---|---|---|
| 语言 | Python 声明式表达 | C++ 命令式实现 |
| 开发者关注 | 算什么，调度交给模板 | 怎么算、怎么搬、怎么分核 |
| 内存与流水 | 框架自动处理 | 显式管理 UB、队列和流水 |
| 适合阶段 | 原型、标准算子 | 性能热点、特殊数据流 |
| 渐进路线 | 先验证功能 | 再优化底层实现 |

让学生比较同一个加法在两种实现中由谁安排数据搬运。


<!--
明确两条路线的抽象层级。TBE 代码短不代表平台自动完成 NPU 编译，Ascend C 源码存在也不代表已在硬件运行。
-->

---

<!-- header: "第7章：自定义算子开发　›　**TBE DSL 向量加法**" -->

<!-- _class: visual -->

## TBE DSL 把声明、调度和编译分层

![TBE DSL 体系结构](../book/img7/dsl_architecture.png)


<!--
沿图依次找到计算表达式、调度和编译入口，对照说明它们各自的职责。
-->

---

<!-- _class: center -->

## 算子首先要有清晰的接口说明

| 接口项 | 需要定义 |
|---|---|
| OpType | 唯一名称，例如 `Add` |
| 输入输出 | 数量、shape、format 与 dtype |
| 属性 | `axis`、`kernel_size`、`eps` 等编译期参数 |
| 信息库 | 注册算子及实现产物 |
| 验证 | 参考结果、容差、边界 shape |

原型或 `.ini` 写错时，计算代码可能正确，但图引擎仍无法找到或正确调用算子。


<!--
让学生先写接口卡片，再写代码。OpType、输入输出、属性和信息库必须一致，否则后面编译和注册会脱节。
-->

---

<!-- _class: center -->

## TBE DSL 加法示例步骤

1. 用 `placeholder` 描述输入张量与 dtype。
2. 用 `broadcast` 对齐输入 shape。
3. 用 `vadd` 描述逐元素加法。
4. 用 `auto_schedule` 生成调度。
5. 用 `build` 与 `run` 进入验证路径。


<!--
分清 add.py 和 run.py。前者描述算子实现与编译入口，后者验证等价 TBE DSL 计算；两者都不能代替 Ascend C 自定义算子包安装。
-->

---

## 最小 TBE DSL 验证骨架

```python
data_c = dsl.vadd(data_a, data_b)
data_d = dsl.vadd(data_c, data_b)
schedule = tvm.create_schedule(data_d.op)
build(schedule, [data_a, data_b, data_d], name="AddTest")
run(a, b, d)
tvm.testing.assert_allclose(
    d.asnumpy(), a.asnumpy() + b.asnumpy() + b.asnumpy())
```

这是 CPU 调试片段。中间结果是 a + b，最终输出是 a + 2b。


<!--
注意 run.py 使用 TBE testing/debug 环境。它证明等价 DSL 计算的数值断言通过，不是 Ascend C 算子包加载或 NPU 执行证据。
-->

---

<!-- _class: center -->

## 怎样给向量加法准备一组可手算的输入？

<div class="split lesson"><div><h3>输入</h3><p>a = [2, −3, 0, 4]</p><p>b = [1, 3, −2, 5]</p></div><div><h3>两次逐元素相加</h3><p>c = a + b = [3, 0, −2, 9]</p><p>d = c + b = [4, 3, −4, 14]</p></div></div>

> 如果最后一个元素总是出错，怎样改变长度来检查尾块？


<!--
在分块边界前后各取一个长度，对照整块、差一个和多一个元素的结果。
-->

---

<!-- header: "第7章：自定义算子开发　›　**Ascend C 内核**" -->


<!-- _class: section -->

# 02

## Ascend C 内核与分块计算

---

<!-- _class: center -->

## Ascend C 把数据流显式写出来

- Host 端准备输入、Tiling 参数并调用 Kernel。
- Device 端 Kernel 在 AI Core 上执行。
- SPMD 让各 Core 运行同一份代码、处理不同区间。
- 每个 Tile 执行 CopyIn、Compute、CopyOut。
- 多核偏移、双缓冲和 UB 容量由开发者管理。


<!--
将 Ascend C 的控制点与 TBE 自动调度对比。重点是开发者要负责数据搬运与多核分配，而不只是写一个加法表达式。
-->

---

## Ascend C Kernel 的关键骨架

```cpp
for (int32_t i = 0; i < loopCount; i++) {
    CopyIn(i);   // Global Memory -> Local Memory
    Compute(i);  // Add on Local Tensor
    CopyOut(i);  // Local Memory -> Global Memory
}
```


<!--
按一次循环追踪搬入、计算和搬出的数据位置。
-->

---

## Ascend C 入口怎样启动分块计算？

```cpp
extern "C" __global__ __aicore__ void add_custom(
    GM_ADDR x, GM_ADDR y, GM_ADDR z,
    GM_ADDR workspace, GM_ADDR tiling) {
    GET_TILING_DATA(tilingData, tiling);
    KernelAdd op;
    op.Init(x, y, z, tilingData.totalLength, tilingData.tileNum);
    if (TILING_KEY_IS(1)) { op.Process(); }
}
```


<!--
这段源码证明实现骨架存在，不证明它已通过 msopgen、自定义算子包安装、ACL 加载和 NPU 执行。
-->

---

<!-- header: "第7章：自定义算子开发　›　**分块计算与板端验证**" -->

<!-- _class: center -->

## Tiling 把大数据切进片上缓冲

| 参数 | 含义 | 约束 |
|---|---|---|
| Tile Size | 每次搬入 UB 的元素数 | 不超过可用缓冲，并满足对齐 |
| Tile Count | 总数据切成的块数 | 由总长度与 Tile Size 决定 |
| Core Assignment | 每个 AI Core 处理的数据区间 | 按 block index 分配 |
| Buffer Budget | 输入、输出和中间量的总占用 | 为双缓冲及临时空间留余量 |

Tiling 不只是按大小切分，还要同时考虑搬运次数、并行度、对齐和边界尾部。


<!--
用矩阵加法的 128×256 数据说明：数据超出 UB 时需要分片；Ascend C 的 Tiling 参数由 Host 计算并传给 Kernel。
-->

---

<!-- _class: center -->

## 分块计算怎样处理最后一块？

<div class="split lesson"><div><h3>能整除</h3><p>每块 128 个元素。</p><p>长度 512 需要 4 块，每块完整处理。</p></div><div><h3>不能整除</h3><p>长度 515 仍有 4 个完整块。</p><p>最后一块只有 3 个有效元素，写回应限制在有效范围。</p></div></div>

> 从零开始编号，最后一块应该写回哪些位置？


<!--
下标为 512、513、514。块大小仅作算例，实际实现还需满足硬件对齐要求。
-->

---

## 片上缓冲能同时装下几块数据？

向量加法需要两份输入和一份输出。假设每块 1024 个 FP16 元素，每个元素占 2 字节。

| 占用项 | 单缓冲 | 双缓冲 |
|---|---:|---:|
| 输入 A 和 B | 4 KiB | 8 KiB |
| 输出 C | 2 KiB | 4 KiB |
| 总计 | 6 KiB | 12 KiB |

双缓冲可以让下一块的搬入与当前块计算重叠。还要为对齐和临时变量留出空间。

<!-- 这是容量算例，不代表板卡可用容量。让学生把 FP16 换成 FP32 重新计算。 -->

---

## 四个计算核怎样分完 10 块数据？

按连续块划分。每核先分 2 块，剩余 2 块各交给前两个核中的一个。

| 核编号 | 起始块号 | 块数 | 最后一块 |
|---|---:|---:|---:|
| 0 | 0 | 3 | 2 |
| 1 | 3 | 3 | 5 |
| 2 | 6 | 2 | 7 |
| 3 | 8 | 2 | 9 |

> 全部核都用“核编号 × 2”作为起点，会重复处理哪几块？

<!-- 错误区间是 0 至 2、2 至 4、4 至 5、6 至 7。块 2 与 4 重复，块 8 与 9 遗漏。 -->

---

<!-- _class: center -->

## 从内核源码到板端调用

1. 用 `msopgen` 生成算子工程与注册骨架。
2. 对齐算子原型、`.ini` 信息库和 Kernel 实现。
3. 编译并安装自定义算子包，记录 `.o`、`.json`、`.so` 与安装位置。
4. 在真实板卡用 AscendCL 加载和执行，保存退出码与原始日志。
5. 对同一输入比较 CPU 参考值、NPU 输出与边界 shape。


<!--
给出可执行的五步流程。每步都要有产物和日志；仅生成 C++ 源码、打印 PASSED 或运行 TBE DSL 等价脚本都不够。
-->

---

<!-- _class: center -->

## 练习：怎样识别一次错误的写回？

<div class="split lesson"><div><h3>构造输入</h3><p>让 x 的值等于元素下标，y 的每一项都是 1。</p><p>为不同分块选择不同的首元素。</p></div><div><h3>检查输出</h3><p>比较每块首尾与参考值。</p><p>若第二块重复第一块，检查搬入与写回的偏移量。</p></div></div>

> 所有输入都填成 1，会漏掉哪一类错误？


<!--
各块数据一样时，读错块也可能得到相同数值。用递增输入能让偏移量错误显现。
-->
