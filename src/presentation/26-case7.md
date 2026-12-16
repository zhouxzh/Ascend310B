---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "案例 7：智能相册"
---

<!-- _class: cover -->

# 案例 7：智能相册

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从一句“海边的日落”找到一张照片

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html">案例教材</a> · <a style="font-size:16px;color:inherit" href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/case7">配套程序</a></div>

<!--
先请学生描述一张记不清文件名的照片。课上用三张合成图验证搜索，避免投影私人相册。
-->

---

<!-- _class: center -->

## 同一张照片，可以怎样找回来？

| 你还记得什么 | 查询方式 | 观察什么 |
|---|---|---|
| 有一张类似的照片 | 用参考图找图 | 排除原图后谁最像 |
| 只记得“海边的日落” | 用中英文描述找图 | 模型和第一名是否变化 |
| 记得照片很宽 | 在搜索中加宽度条件 | 还有哪些照片可选 |

> 课堂上上传三张图，记录每个模型新增的向量数、首图和等待时间。

先预测一下，输入“海边的日落”和 `sunset by the sea` 时，哪一步会用到不同的模型？

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#从几千张照片中找出海边的日落">从几千张照片中找出海边的日落</a></div>

<!--
先让学生预测三次查询会用到几个模型。讲完原理后回到这个问题，用页面上的模型标识和检索排名验证。
-->

---

<!-- _class: section -->

# 01

## 照片和文字怎样变成向量

从 ResNet50 的图像特征讲到 CLIP 的图文配对。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#神经网络怎样表示照片和文字">神经网络怎样表示照片和文字</a></div>

<!--
先沿图像分支走一遍，再考虑文字怎么接入。让学生分别记住网络的输入、汇总特征的位置和输出维度。
-->

---

<!-- _class: visual -->

## ResNet50 怎样把一张照片变成 2048 个数？

<figure><img src="../experiment/img7/rn50-stages.png" alt="ResNet50 四个残差阶段的空间尺寸和通道数" style="width:100%;max-height:255px"></figure>

四组瓶颈块各有 3、4、6、3 个。去掉分类层，对每个通道的 49 个位置求平均。

<figure><img src="../experiment/img7/resnet50-search.png" alt="ResNet50 相似图结构" style="width:100%;max-height:101px"></figure>

参考图与图库照片用同一模型编码，归一化后在独立索引中查找近邻。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#resnet50-经典相似图">以图搜图</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#一张照片怎样变成-2048-个数">2048 维特征</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#神经网络怎样表示照片和文字">网络原理</a></div>

<!--
相册使用 ImageNet 预训练的 ResNet50，保留全局平均池化后的向量。它可以找相似图片，没有文本编码器。 教材图1。
沿上排向右，再沿下排向左。标注顺序是高、宽、通道。16 个块各有三层卷积，连同入口卷积和原分类层共 50 层。 教材图2。
-->

---

<!-- _class: visual -->

## 残差相加要求两条路径的形状一致

<figure><img src="../experiment/img7/rn50-shortcut.png" alt="残差块中的恒等捷径与投影捷径" style="width:100%;max-height:407px"></figure>

尺寸不变时直接传递输入。降采样时，捷径也要调整分辨率和通道数。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#残差块的两条路径怎样相加">残差块的两条路径怎样相加</a></div>

<!--
让学生读出下排两条分支的输出。主分支在 3×3 卷积中降采样，捷径用步幅 2 的 1×1 卷积，输出都为 28×28×512。 教材图3。
-->

---

<!-- _class: visual -->

## 为什么把 256 个通道先压到 64 个？

<figure><img src="../experiment/img7/rn50-bottleneck.png" alt="瓶颈块内的通道压缩、空间卷积和通道恢复" style="width:100%;max-height:230px"></figure>

| 卷积方案 | 卷积核权重数的计算 | 合计 |
|---|---|---:|
| 直接做 3×3 卷积 | 9 × 256 × 256 | 589824 |
| 先压缩再恢复 | 256 × 64 + 9 × 64 × 64 + 64 × 256 | 69632 |

空间卷积只处理 64 个通道，恢复到 256 个通道后再与捷径相加。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#瓶颈块为什么先降维再升维">瓶颈块为什么先降维再升维</a></div>

<!--
请学生计算 256×64 加 9×64×64 再加 64×256。3×3 卷积只处理较窄的通道，最后恢复通道数，才能和捷径相加。 教材图4。
-->

---

<!-- _class: visual -->

## CLIP 怎样给一张照片和一句话打分？

<figure><img src="../experiment/img7/clip-pair.png" alt="CLIP 双编码器把图像和文字投影到共同空间" style="width:100%;max-height:232px"></figure>

用二维单位向量举例。查询为 **(1, 0)**，分别与两张照片的向量做内积。

| 照片 | 已保存的图像向量 | 内积 | 排名 |
|---|---|---:|---:|
| 甲 | (0.8, 0.6) | 0.8 | 1 |
| 乙 | (0.6, 0.8) | 0.6 | 2 |

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#clip-的共同向量空间">图文对齐</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#为什么能按相似度排序">相似度排序</a></div>

<!--
CLIP 是两套图文网络共有的对比预训练方法。两条分支各自投影，在同一模型内归一化后用内积计算余弦相似度。 教材图5。
请学生把查询换成 (0, 1)，两张照片的次序会交换。实际向量维度更高，计算规则相同。
-->

---

<!-- _class: visual -->

## 横看一行选描述，竖看一列找照片

<figure><img src="../experiment/img7/clip-batch.png" alt="每行是一张照片，每列是一句描述，对角线为原始配对" style="width:100%;max-height:407px"></figure>

训练时提高原始配对的相对得分。对角线标出了三对训练样本。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#图文配对怎样教会网络检索">图文配对怎样教会网络检索</a></div>

<!--
先指第一行，再指第一列。按行和按列分别计算交叉熵并取平均。未配对的照片也可能符合这句话，实际检索允许多个相关结果。 教材图6。
-->

---

<!-- _class: visual -->

## Transformer 怎样区分日落和日出？

<figure><img src="../experiment/img7/clip-transformer.png" alt="采用前置层归一化的 Transformer 编码层" style="width:100%;max-height:215px"></figure>

1. **自注意力**　每个词元用查询和键算出权重，再汇总其他位置的值。
2. **前馈网络**　对每个位置分别变换通道，保留序列长度。
3. **残差连接**　两个加号分别保留输入和中间结果。

把“海边的日落”改成“海边的日出”，哪些词元的上下文会改变？

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#transformer-怎样读懂一句话">Transformer 怎样读懂一句话</a></div>

<!--
这是 MobileCLIP 的前置归一化结构。每个头用查询和键算出权重，再汇总值。两个加号都保留一条残差路径，可与图像的残差块对照。 教材图7。
-->

---

<!-- _class: visual -->

## 同一句描述，中文和英文分别查哪个索引？

**英文 · MobileCLIP-S0**　sunset by the sea

<figure><img src="../experiment/img7/mobileclip-encoding.png" alt="MobileCLIP 编码结构" style="width:100%;max-height:176px"></figure>

**中文 · Chinese-CLIP RN50**　海边的日落

<figure><img src="../experiment/img7/chinese-clip-encoding.png" alt="Chinese-CLIP 编码结构" style="width:100%;max-height:176px"></figure>

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#mobileclip-s0-英文检索">MobileCLIP-S0</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#chinese-clip-rn50-中文检索">Chinese-CLIP RN50</a></div>

<!--
把英文查询 sunset by the sea 和一张照片分别代入。77 是固定序列长度，不能直接当作英文单词数。 教材图8。
以“海边的日落”为例，句首加 [CLS]，句尾加 [SEP]，不足的位置用 [PAD] 补齐。词表的行号决定输入编号。 教材图11。
-->

---

<!-- _class: visual -->

## 图像在低分辨率上做注意力，文本取结束标记

<figure><img src="../experiment/img7/mobileclip-branches.png" alt="MobileCLIP-S0 的 MCi0 图像分支与 MCt 文本分支" style="width:100%;max-height:407px"></figure>

MCi0 在 8×8 的特征图上计算全局关系。MCt 用四层 Transformer 编码文字。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#mci0-在哪里使用自注意力">图像编码器 MCi0</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#mct-从哪个位置取出句向量">文本编码器 MCt</a></div>

<!--
前三阶段的 RepMixer 块混合相邻位置。图像末端平均池化后投影。MCt 在四层编码器前后各有一个 RepMixer，每层有 8 个注意力头，最终取结束标记。 教材图9。
-->

---

<!-- _class: visual -->

## 推理前，怎样把三条卷积分支合成一条？

<figure><img src="../experiment/img7/mobileclip-fusion.png" alt="多分支卷积在推理前的等价合并" style="width:100%;max-height:407px"></figure>

把批归一化折入卷积，将卷积核对齐后分别相加权重和偏置。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#训练时的多条分支怎样合并">训练时的多条分支怎样合并</a></div>

<!--
1×1 核放到 3×3 核中心，恒等映射也可写成中心为 1 的核。激活放在求和之后，不能跨过分支内的非线性激活随意合并。 教材图10。
-->

---

<!-- _class: visual -->

## 图像按位置加权，中文取句首特征

<figure><img src="../experiment/img7/cnclip-branches.png" alt="Chinese-CLIP RN50 的注意力池化与中文 RBT3 编码" style="width:100%;max-height:407px"></figure>

改进的 RN50 采用注意力池化。RBT3 取三层编码后的 [CLS] 向量再投影。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#改进的-rn50-怎样汇总画面">注意力池化</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#中文分支为什么取首位置">中文编码</a></div>

<!--
与普通 ResNet50 对照。三个 3×3 卷积和平均池化构成入口，末端给 49 个位置加一个均值位置。中文分支每层有 12 个头，隐藏宽度为 768。 教材图12。
-->

---

<!-- _class: visual -->

## 同一张照片要存几份向量？

<figure><img src="../experiment/img7/album-encoder-choice.png" alt="三种检索网络的输入、特征汇总方式和独立索引" style="width:100%;max-height:407px"></figure>

三个模型各存一份。按单精度计算，每张照片的三份向量合计 14 KiB。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#同一张照片该查哪个索引">索引选择</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#模型规模和图库占用怎样估算">存储估算</a></div>

<!--
512、1024、2048 维分别占 2、4、8 KiB。两个 RN50 的训练目标和池化方法不同，截短向量也无法共享索引。 教材图13。
-->

---

<!-- _class: section -->

# 02

## 检索效果和模型耗时

先看目标图排第几，再看每次编码要多久。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-model-results">神经网络的检索效果与推理性能</a></div>

<!--
请学生分开记录图库大小、计时对象和板型。500 张图库的排名、三图课堂实验和转换误差各回答一个问题。
-->

---

<!-- _class: visual -->

## 把候选从一张放宽到三张，能多找到多少？

<figure><img src="../experiment/img7/album-recall.png" alt="同一图库中中英文查询的前 K 项命中率" style="width:100%;max-height:407px"></figure>

500 张 COCO-CN 照片，中英文各查 20 次。前三名命中率分别为 95% 和 100%。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#在-500-张照片中能否找到目标">图库命中率</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-model-results">模型实测</a></div>

<!--
前 K 项里至少有一张相关照片算一次命中。中文从 16 次增至 19 次，英文从 18 次增至 20 次。每条查询影响 5 个百分点，不能据此给两种语言排优劣。 教材图14。
-->

---

<!-- _class: visual -->

## 500 张图库中，哪一步最费时？

<figure><img src="../experiment/img7/album-p50.png" alt="8T 上图像与文本编码的耗时中位数" style="width:100%;max-height:407px"></figure>

第一次 8T 测量中，英文编码用时 12.57 ms，查找前三项只用 0.41 ms。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#_8t-上的图像和文本编码耗时">8T 上的图像和文本编码耗时</a></div>

<!--
两次测量均来自 310B4。图中为 P50。第一次 MobileCLIP 图像编码为 55.90 ms，上传时提前完成这一步，搜索时可直接查已有向量。 教材图15。
-->

---

<!-- _class: visual -->

## 怎样读出较慢请求的等待时间？

<figure><img src="../experiment/img7/album-p95.png" alt="8T 上图像与文本编码的第 95 百分位耗时" style="width:100%;max-height:407px"></figure>

P50 是中位数。P95 表示约 95% 的请求能在这个时间内完成。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#_8t-上的图像和文本编码耗时">8T 上的图像和文本编码耗时</a></div>

<!--
与上一页对照同一个编码器。每次单线程预热 20 次，计时 3 轮，每轮 100 次。两组柱都来自 8T 的 500 张图库实验。 教材图16。
-->

---

<!-- _class: center -->

## 两块板分别核对 24 对输出向量

| 原生模型 | 8T | 20T |
|---|---|---|
| 目标芯片 | Ascend310B4 | Ascend310B1 |
| ONNX 与 OM 输出对数 | 24 | 24 |
| 最低余弦相似度 | 约 0.999961 | 约 0.999961 |

两块板使用同一组 ONNX、CANN 8.0.0 和 Python 3.9.25，各自运行原生 OM。

两块板都超过 0.995 的数值门槛。检索质量还要看排名。

**计数方法**　每个图像分支使用 3 张练习图和 4 张合成图。文本分支分别处理 1 条英文和 2 条中文，合计 3 × 7 + 1 + 2 = 24 对。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#用三张练习图复测两个板型">用三张练习图复测两个板型</a></div>

<!--
固定同一组 ONNX，板端均使用 CANN 8.0.0 和 Python 3.9.25。七张图包括三张练习图和四张固定种子的合成图。该门槛判断转换前后数值是否接近。
-->

---

<!-- _class: visual -->

## 同一张红黄图和两条查询，五个编码器各用多久？

<figure><img src="../experiment/img7/album-class-model.png" alt="两种板型上三个图像编码器和两个文本编码器的耗时" style="width:100%;max-height:407px"></figure>

英文编码 P50 为 8T 12.58 ms、20T 9.22 ms。图像编码的变化方向相反。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#用三张练习图复测两个板型">用三张练习图复测两个板型</a></div>

<!--
每对数字依次为 8T、20T。Chinese-CLIP 图像 P50 为 39.85、40.98 ms，中文为 12.01、8.02 ms。ResNet50 为 32.02、33.35 ms。单线程预热 20 次，随后每轮 100 次、共三轮。 教材图17。
-->

---

<!-- _class: visual -->

## 同一份 ONNX 怎样部署到两种芯片？

<figure><img src="../experiment/img7/album-model-deploy.png" alt="智能相册模型转换与部署流程" style="width:100%;max-height:407px"></figure>

电脑导出固定批量的编码器，板端 ATC 按目标芯片编译。分词器单独随包部署。

8T 选择 Ascend310B4，20T 选择 Ascend310B1。部署前核对芯片、编译目标和 OM 校验值。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#从训练权重到板端模型">从训练权重到板端模型</a></div>

<!--
从右侧箭头转到下排向左读。8T 对应 310B4，20T 对应 310B1。已有原生模型包时可跳过转换。文本输入是 int64 词元编号。 教材图18。
-->

---

<!-- _class: center -->

## 输出差异很大时，先检查输入像素

同一个 MobileCLIP 图像编码器，两块板上都观察到以下变化。

| 输入方式 | ONNX 与 OM 输出的余弦相似度 |
|---|---:|
| 直接输入含负值的正态随机数 | 0.2135 |
| 8 位图像转 RGB，像素除以 255 | 0.999989 |

先用相册实际的预处理流程复查，再判断是否需要调整精度。

**复查顺序**　确认颜色通道为 RGB，检查像素范围为 0 到 1，再用同一张照片分别计算两份向量。

**判断题**　两份向量几乎重合，就能保证每次都找到目标照片吗？请用前面的 500 张图库实验解释。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#选择性-fp32-fp16-与误差定位">选择性 FP32/FP16 与误差定位</a></div>

<!--
本页是输入范围诊断，和前面 24 对输出中的最低值分开读。允许部分算子采用 FP16，不代表输入输出都必须改成 FP16。
-->

---

<!-- _class: visual -->

## 精度配置怎样决定是否保留？

<figure><img src="../experiment/img7/precision-selection.png" alt="混合精度配置的验证与选择" style="width:100%;max-height:407px"></figure>

候选方案依次检查向量误差、检索命中率和耗时。任一项未达标就保留原模型。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#选择性-fp32-fp16-与误差定位">选择性 FP32/FP16 与误差定位</a></div>

<!--
这是 8T 上的候选筛选规则。36 个输入均应达到 0.995，再查 500 张图库的英文召回率，最后检查 P50 是否不超过原来的 90%。不要把门槛当成已取得的提速。 教材图19。
-->

---

<!-- _class: section -->

# 03

## 程序怎样把模型接入相册

沿着上传、查询和显示三条路径，找出哪些数据可以复用。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#智能相册的程序架构">智能相册的程序架构</a></div>

<!--
请学生先指出手机和开发板各负责什么，再观察计算向量与显示照片之间的联系。
-->

---

<!-- _class: visual -->

## 手机和相框怎样共用一台开发板？

<div class="split" style="grid-template-columns: 73% 1fr;gap:24px"><figure><img src="../experiment/img7/network-architecture-textbook.png" alt="局域网相册客户端、FastAPI、索引及NPU的连接关系" style="width:100%;max-height:465px"></figure><div><strong>浏览器</strong><p>上传、搜索和设置都访问 7860 端口。</p><strong>开发板</strong><p>NPU 编码，SQLite 存向量，FAISS 检索。</p><strong>网络相框</strong><p>主动请求当前照片，内容未变时复用缓存。</p></div></div>

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#网络结构与请求处理">网络连接</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#智能相册的程序架构">程序架构</a></div>

<!--
指明 FastAPI 服务的 7860 端口，HDMI 触摸屏与局域网终端的连接方式不同。课堂限可信局域网，避免暴露公网。 教材图23。
-->

---

<!-- _class: visual -->

## 上传时计算一次，搜索时反复使用

<figure><img src="../experiment/img7/album-data.png" alt="相册数据处理流程" style="width:100%;max-height:407px"></figure>

SQLite 保存照片和向量，FAISS 按模型建立索引。两条路径在检索时相遇。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#照片入库和查询">照片入库和查询</a></div>

<!--
从一张图入库开始读图。文件哈希用于去重，照片编号用于把向量搜索结果关联回原图。向量和原图都按私人数据管理。 教材图21。
-->

---

<!-- _class: visual -->

## 自动选择怎样决定查哪个索引？

<figure><img src="../experiment/img7/album-query-routing.png" alt="文字与图片查询的模型选择流程" style="width:100%;max-height:407px"></figure>

查询中含中日韩字符时选 Chinese-CLIP。其余文字和图片默认选 MobileCLIP。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#自动路由">自动路由</a></div>

<!--
让学生预测中英文混合查询会走哪一条路径。手动指定时还要核对输入类型，ResNet50 只能接收图片。 教材图22。
-->

---

<!-- _class: visual -->

## 文件传完了，为什么还搜不到？

<figure><img src="../experiment/img7/album-upload-job.png" alt="照片上传后的任务状态变化" style="width:100%;max-height:407px"></figure>

服务器返回任务编号后，浏览器继续查询进度。等索引更新完成，再核对数量。

| 页面现象 | 下一步 |
|---|---|
| 文件传输完成，仍在排队 | 用任务编号查看索引进度 |
| 任务完成，照片数没增加 | 核对重复、跳过和新增数量 |

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#上传任务状态机">上传任务状态机</a></div>

<!--
虚线表示轮询。用 /api/jobs/{job_id} 读状态。completed 后查看重复和跳过数量，failed 时按任务编号定位错误。 教材图24。
-->

---

<!-- _class: visual -->

## 切换查询语言时，模型怎样切换？

<figure><img src="../experiment/img7/album-model-lock.png" alt="NPU 编码时的模型复用与切换" style="width:100%;max-height:407px"></figure>

同一模型可复用。换模型时先释放旧模型，再加载新模型，控制 NPU 内存峰值。

**连续搜两句中文**　若中途没有切换模型，可直接复用 Chinese-CLIP。

**再搜一句英文**　自动模式切换到 MobileCLIP。切换与编码共用一把锁。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#npu-运行时与串行资源管理">NPU 运行时与串行资源管理</a></div>

<!--
模型管理器用同一把锁保护模型切换和编码。若在两次中文搜索之间又来了图片索引任务，第二次中文搜索也可能需要重新加载。 教材图25。
-->

---

<!-- _class: visual -->

## 轮播怎样从候选照片中挑出一张？

<figure><img src="../experiment/img7/album-selection-score.png" alt="智能轮播的三项评分与默认权重" style="width:100%;max-height:407px"></figure>

默认按语义、日期和天气加权，优先选择最近 12 张显示记录之外的照片。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#智能选图怎样利用日期和天气">智能选图怎样利用日期和天气</a></div>

<!--
时间优先读 EXIF，缺失时用上传时间。新图没有兼容标签时天气项为零。全部照片都在记录中时，取完整排名的第一张。 教材图27。
-->

---

<!-- _class: visual -->

## 点「下一张」时会重新查询天气吗？

<figure><img src="../experiment/img7/album-next-photo.png" alt="手动切换下一张照片时的候选队列处理" style="width:100%;max-height:407px"></figure>

候选可用时从队列取图。队列失效或耗尽时，复用已有天气数据重新排序。

**跳过**　候选已删除、不可用或正在显示时，继续取下一项。

**重新排序**　图库、设置或天气变化会使队列失效。换图后浏览器再请求 JPEG。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#点「下一张」时是否需要重新计算">点「下一张」时是否需要重新计算</a></div>

<!--
切换照片与下载 JPEG 是两个阶段。语义查询出错时，日期与天气仍可参与选图，仅凭轮播正常无法判断 NPU 是否工作。 教材图28。
-->

---

<!-- _class: section -->

# 04

## 在浏览器里完成一次检索

用 ChatGPT 或 DSH 核对服务，再用三张练习图验证索引和排名。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#启动智能相册">用 ChatGPT 或 DSH 做 Vibe Coding 实验</a></div>

<!--
课堂共用相册直接使用教师提供的网址。独立板才需要检查部署和启动条件。
-->

---

<!-- _class: center -->

## 新板先下载相册模型

在开发板上激活 ascend 并加载 CANN，再执行以下命令。

```bash
cd ~/Ascend310B/samples/case7
python scripts/download_models.py
python scripts/download_models.py --check
cat models/.active-tier
```

8T 与 20T 有各自的编码器。即使文件名相同，也要按本板目录和校验值选取。普通检索沿用默认模型。

<div class="source"><a href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-native-release">在新开发板上部署原生模型</a></div>

---

<!-- _class: center -->

## 共用相册直接访问，独立开发板先核对环境

**共用相册**　接入同一局域网，打开教师提供的网址。已有三张练习图时直接搜索。

**独立开发板**　新装时按芯片选包，8T 对应 310B4，20T 对应 310B1。使用教材固定版本，核对总清单和包内 21 项 SHA-256。

| 助手 | 可以交给它的任务 |
|---|---|
| ChatGPT | 分析脱敏结果，或用只读插件的 `ascend_probe` 检查板型和环境 |
| DSH | 核对板型与案例目录。有执行权限时，按需启动指定版本 |

已有服务就沿用。仅在服务未运行且 7860 端口空闲时启动。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#选择自己的实验环境">环境</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-native-release">部署</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#用-chatgpt-检查相册">ChatGPT</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#用-dsh-检查或启动相册">DSH</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#启动智能相册">实验</a></div>

<!--
从页脚打开原生模型部署步骤。模型标签 case7-native-v1.0.0，固定版本 39aca8ac556fcf4232a4d4222b97c58680239e06。GitHub 程序固定提交 9b7f87594a0bbbc9cd996572abbfe99a1052a860。核对 ascend 环境和 CANN，保留已有图库。
可直接提问“请检查目标板型号、模型转换目标和已运行的服务，列出实际读到的值。”两块板都在 ~/Ascend310B/samples/case7 运行 python scripts/download_models.py --check。只读插件不能代替启动操作。
-->

---

<!-- _class: center -->

## 网页能打开，还要检查哪三个接口？

| 在相册网址后打开 | 上传前记录 |
|---|---|
| `/api/health` | `status=ready`，`backend=npu` |
| `/api/models` | MobileCLIP-S0、Chinese-CLIP RN50、ResNet50 |
| `/api/index/stats` | 照片总数和每个模型的向量数 |

请 ChatGPT 分析脱敏字段，或让有权限的 DSH 直接读取。

**空图库的预期变化**　首次上传三张不同的照片后，照片数从 0 增到 3，每个模型的向量数也应从 0 增到 3。

**检查重复上传**　再次上传同一份 PNG，照片和向量计数都应保持不变。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-check">核对服务和模型</a></div>

<!--
前两项是服务和模型检查。真实编码还要结合上传后的向量增量与搜索结果。删去地址、凭据和私人文件名后再分享接口结果。
-->

---

<!-- _class: visual -->

## 保存这三张原始练习图

<div style="display:flex;gap:24px;justify-content:center"><a href="/experiment/img7/case7-warm.png"><img src="../.vuepress/public/experiment/img7/case7-warm.png" alt="红黄几何图形" style="width:325px;height:244px"></a><a href="/experiment/img7/case7-cool.png"><img src="../.vuepress/public/experiment/img7/case7-cool.png" alt="蓝绿几何图形" style="width:325px;height:244px"></a><a href="/experiment/img7/case7-mono.png"><img src="../.vuepress/public/experiment/img7/case7-mono.png" alt="黑白条纹" style="width:325px;height:244px"></a></div>

从左到右依次为红黄几何图形、蓝绿几何图形和黑白条纹。点击图片打开原始 PNG。

三张图片均为 640 × 480。保留原始文件，后面将按文件哈希去重，并用宽度筛选验证空结果。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-upload">上传第一组图片</a></div>

<!--
三张图均为 640×480。请保存原文件，截图和重新压缩会改变哈希。也可在教材对应小节下载。
-->

---

<!-- _class: visual -->

## 上传后依次观察两条进度

<div class="split" style="grid-template-columns: 58% 1fr;gap:32px"><figure><img src="../experiment/img7/album-upload.png" alt="上传面板中的文件传输和 NPU 索引进度" style="width:100%;max-height:470px"></figure><ol><li>点「上传」，再点「选择照片」，选中三张练习图。</li><li>点「上传并建立 NPU 索引」。</li><li>依次观察「文件传输」和「NPU 索引」，等到「全部完成」。</li></ol></div>

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#从传输进度看到索引进度">从传输进度看到索引进度</a></div>

<!--
先看文件传输，再看 NPU 索引。等页面提示全部完成后再查数量。固定提交的提示文字略有不同，可直接比较索引统计。 教材图30。
-->

---

<!-- _class: visual -->

## 三张新图应增加多少个向量？

<div class="split" style="grid-template-columns: 58% 1fr;gap:32px"><figure><img src="../experiment/img7/album-gallery.png" alt="图库中的三张练习图，点击缩略图可切换主屏照片" style="width:100%;max-height:470px"></figure><ol><li>点「图库」，再点「刷新图库」。</li><li>点缩略图，把它设为当前照片。</li><li>复查索引统计。若三张都是新图，每个模型新增 3 个向量，共 9 个。</li></ol></div>

**再上传一次红黄图**　核对新增 0、重复 1。若使用共用相册，请比较上传前后的增量。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#从传输进度看到索引进度">从传输进度看到索引进度</a></div>

<!--
点一张缩略图设为当前照片。再读 /api/index/stats，对比 available_photos 和 embeddings_by_model。重复上传红黄图，观察新增 0、重复 1。 教材图31。
-->

---

<!-- _class: visual -->

## 先用中文搜索，再只改查询词

<div class="split" style="grid-template-columns: 58% 1fr;gap:32px"><figure><img src="../experiment/img7/album-search.png" alt="智能搜索中的查询词、模型选择和筛选条件" style="width:100%;max-height:470px"></figure><ol><li>点「搜索」，把「语义模型」设为「自动选择」。</li><li>在「搜索照片」输入“黄色和红色的几何图形”，点「开始 NPU 搜索」。</li><li>改搜 yellow and red geometric artwork，比较模型名称和首图。</li></ol></div>

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#分别用中文和英文找图">分别用中文和英文找图</a></div>

<!--
在「搜索照片」输入查询，点「开始 NPU 搜索」。记下模型标识、返回数量、首图和最高相关度。再输入 yellow and red geometric artwork 重复操作。 教材图33。
-->

---

<!-- _class: center -->

## 先看模型怎样排序，再看筛选如何改变结果

两块板使用各自的原生模型，在同一组三张练习图中得到以下结果。

| 查询词 | 自动选择的模型 | 第一张 | 最高相关度 |
|---|---|---|---:|
| 黄色和红色的几何图形 | Chinese-CLIP | 红黄图 | 52.5% |
| yellow and red geometric artwork | MobileCLIP | 红黄图 | 28.4% |
| 黑白条纹 | Chinese-CLIP | 黑白图 | 56.0% |

两个模型的打分尺度不同，先看目标图排在第几位。

**只改一个条件**　保留“黑白条纹”，把「最小宽度」改为 700，再点「开始 NPU 搜索」。三张图都只有 640 像素宽，两块板均返回空列表。清空限制再搜一次。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#分别用中文和英文找图">中英文检索</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#复核课堂三图实验">三图实测</a></div>

<!--
8T 和 20T 的首图和所列百分数一致。百分数是单次查询的相关度，不能当作 500 张图库上的召回率。请学生先预测换成黑白条纹后哪张应排第一。
如果共用相册还有其他较大照片，结果未必为空。先检查筛选条件和索引数量，再排查模型。
-->

---

<!-- _class: center -->

## 以红黄图为参考，哪张图更相似？

在独立开发板上按文件哈希找出三张图，只读已有的 ResNet50 向量。排除红黄图本身，再比较内积。

| 另一张照片 | 8T | 20T |
|---|---:|---:|
| 蓝绿几何图形 | 0.8595 | 0.8595 |
| 黑白条纹 | 0.7187 | 0.7187 |

两块板都把形状相同的蓝绿图排在前面。

**换一张参考图**　在教材的只读示例中把 `target = "warm"` 改为 `target = "mono"`。先预测另外两张图的次序，再运行验证。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#用一张照片查找相似图">用一张照片查找相似图</a></div>

<!--
从页脚打开教材中的 SQLite 只读示例。可请 DSH 执行或用 ChatGPT 解释。已有向量无需重新编码，这与新上传一张查询图的接口计时不同。
-->

---

<!-- _class: visual -->

## 用三张图观察轮播和重复抑制

<div class="split" style="grid-template-columns: 58% 1fr;gap:32px"><figure><img src="../experiment/img7/album-settings.png" alt="服务器设置中的换图间隔、远程网页刷新和重复抑制" style="width:100%;max-height:470px"></figure><ol><li>轻触主屏，点「下一张」或「上一张」。</li><li>点「暂停轮播」，等过一次换图间隔，再点「继续轮播」。</li><li>在独立实例将「重复抑制图片数」设为 2，点「保存配置」。记录四次换图后恢复原值。</li></ol></div>

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#观察换图和暂停">观察换图和暂停</a></div>

<!--
仅在独立实例修改设置。记下触摸屏自动换图、远程网页刷新和重复抑制图片数。将重复抑制图片数设为 2，点「保存配置」，记录连续四次文件名，最后恢复原设置。 教材图34。
-->

---

<!-- _class: section -->

# 05

## 电子纸相框扩展实验

区分设备登记、主动取图和屏幕刷新。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#电子纸相框扩展实验">电子纸相框扩展实验</a></div>

<!--
没有相框的同学可直接进入程序测试。PhotoPainter 和 E1002 通过局域网取图，直连 E6 使用独立的帧格式。
-->

---

<!-- _class: visual -->

## 先唤醒相框，再核对型号和硬件 ID

<figure><img src="../experiment/img7/album-device-pair.png" alt="电子纸相框的唤醒、发现与首次拉图" style="width:100%;max-height:407px"></figure>

进「设备」的「发现与配对」，点「发现局域网电子相册」，确认后点「验证并注册设备」。

PhotoPainter 按 BOOT，E1002 按 Wake/Refresh。找不到时，输入当前 IP，点「读取并验证 IP」。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#在设备面板查看相框">配对</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#esp32-深度休眠后的唤醒与-310b-发现">唤醒与发现</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#电子纸相框扩展实验">相框扩展</a></div>

<!--
PhotoPainter 按 BOOT，E1002 按绿色 Wake/Refresh。未发现时输入当前 IPv4 并点「读取并验证 IP」。不要按同名主机或列表次序配对。 教材图36。
-->

---

<!-- _class: visual -->

## 已注册的相框为什么还没换图？

<figure><img src="../experiment/img7/program-flow-textbook-display.png" alt="显示控制与设备按ETag请求图片" style="width:100%;max-height:407px"></figure>

在「总览」核对最近拉图时间。设备休眠时不会取图，内容未变时可收到 304。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#esp32-与-photopainter">ESP32 与 PhotoPainter</a></div>

<!--
202/awaiting_pull 只表示登记完成。对照服务器请求记录、返回状态和屏幕画面，逐一确认。保持私有缓存策略，限可信局域网使用。 教材图35。
-->

---

<!-- _class: visual -->

## 竖屏倒置时，先分清照片方向和安装方向

<figure><img src="../experiment/img7/album-display-orientation.png" alt="照片方向校正与 JPEG 输出" style="width:100%;max-height:407px"></figure>

先校正 EXIF，再按设备配置输出 JPEG。PhotoPainter 与 E1002 的安装补偿不同。

**PhotoPainter**　可用 480×800 竖屏，固件安装补偿为 180°。

**E1002**　只接受横屏，补偿为 0°。服务器无需再把 JPEG 倒转一次。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#横竖屏图像方向">横竖屏图像方向</a></div>

<!--
PhotoPainter 可用 480×800 竖屏，安装补偿为 180 度。E1002 只接受横屏，补偿为 0 度。固件负责物理补偿，避免再次旋转 JPEG。 教材图37。
-->

---

<!-- _class: visual -->

## E6 一帧为什么正好是 192000 字节？

<figure><img src="../experiment/img7/album-e6-frame.png" alt="E6 六色图像的编码与打包" style="width:100%;max-height:407px"></figure>

800 × 480 个像素，每两个像素打包为 1 字节。高半字节保存前一个像素。

**打包示例**　红色编号为 3，蓝色为 5。两个像素按红、蓝顺序打包，得到 `0x35`。

模拟运行可检查编码和命令顺序。实屏刷新还需核对驱动板与接线。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#e6-图像处理方法">E6 图像处理方法</a></div>

<!--
举例说明红 3 和蓝 5 组成 0x35。dry-run 检查编码与命令顺序，真实刷新另需确认驱动板、接线和面板。 教材图38。
-->

---

<!-- _class: section -->

# 06

## 从搜索结果回到程序耗时

把已有向量检索、查询编码和接口返回分别计时。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#src-experiment-case7-board-evidence">相册程序的功能与性能测试</a></div>

<!--
请学生区分板内接口耗时和手机端从点击到看见照片的总时间。
-->

---

<!-- _class: visual -->

## 500 张图库上，两次 8T 测量怎样读？

<figure><img src="../experiment/img7/album-history-service.png" alt="500 张图库的向量查询、以图搜图与文本搜索接口耗时" style="width:100%;max-height:407px"></figure>

第一次英文、中文接口 P95 分别为 19.56、18.42 ms，第二次为 20.03、19.60 ms。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-api-timing">接口计时</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#src-experiment-case7-board-evidence">程序测试</a></div>

<!--
两次都是 310B4，图中以图搜图包含 MobileCLIP 图像编码。先让学生指出图例的两轮测量，避免误读成两块板。 教材图41。
-->

---

<!-- _class: visual -->

## 三图相册中，查向量和调用接口相差多少？

<figure><img src="../experiment/img7/album-class-service.png" alt="课堂两板的向量检索、以图搜图和中英文接口耗时" style="width:100%;max-height:407px"></figure>

两块板查已有向量的 P50 都约为 0.20 ms。接口还要处理请求、编码和返回结果。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-api-timing">从搜索接口到浏览器显示</a></div>

<!--
8T 和 20T 分别使用原生 OM。以图搜图 P50 为 34.70 和 36.17 ms，其中包含查询图片的 MobileCLIP 编码。各项单独计时，不能相加。 教材图42。
-->

---

<!-- _class: center -->

## 中英文搜索接口在两块板上各花多久？

**三张练习图，返回前三项，耗时单位为毫秒。**

| 查询语言 | 8T P50 | 8T P95 | 20T P50 | 20T P95 |
|---|---:|---:|---:|---:|
| 英文 | 18.42 | 18.82 | 15.83 | 16.54 |
| 中文 | 17.68 | 18.12 | 14.42 | 14.91 |

板内访问接口，未计入局域网传输、缩略图下载和浏览器绘制。

**再测一次**　从点「开始 NPU 搜索」计时，到三张缩略图全部出现为止。对照板内耗时，说明两种计时分别覆盖了哪些步骤。

**读表练习**　20T 的中文请求中，约 95% 在 14.91 ms 内返回。这个时间包含照片显示吗？

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#album-api-timing">从搜索接口到浏览器显示</a></div>

<!--
表中保留两位小数，使用教材图42的原始数据。单线程预热 20 次，计时三轮，每轮 100 次。让学生从点击按钮开始另计一次等待时间，比较两个计时范围。
-->

---

<!-- _class: center -->

## 课堂练习：解释一次排名变化和一次空结果

1. 固定图库，改写查询词，记下模型名称和目标图名次。
2. 固定查询词，只改宽度限制，说明哪些照片被排除了。
3. 用 ChatGPT 或 DSH 改进空结果提示，在本地验证后再展示。

> 哪些现象能证明模型完成了编码？哪些只能说明网页可以访问？

| 改变的条件 | 保持不变 | 记录结果 |
|---|---|---|
| 查询词 | 图库、模型、筛选条件 | 首图和目标图名次 |
| 最小宽度 | 图库、模型、查询词 | 候选数量和空结果提示 |

用同一组照片复查，最后恢复轮播设置。

<div class="source"><a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#实验练习与拓展">课堂练习</a> · <a style="font-size:16px;color:inherit" href="https://zhouxzh.github.io/Ascend310B/experiment/case7.html#让助手改进一次搜索体验">改进提示</a></div>

<!--
把模型、候选集合和计时范围说清楚。只在本地开发副本中修改提示，不改模型或排序。演示后恢复设置，保留图库和原有服务。
-->
