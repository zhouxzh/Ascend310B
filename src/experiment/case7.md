# 案例 7：智能相册

## 从几千张照片中找出海边的日落

手机里的照片通常叫作 `IMG_0321.jpg`。如果只记得照片里有海滩和落日，不记得拍摄日期，按文件名搜索就很难找到它。智能相册把照片和描述它的句子都转换成一组数，再按两者的相似程度排列照片。这个过程叫作**语义检索**。

按文件名搜索依赖人留下的文字，按画面内容搜索则要解决两个问题。第一，拍摄角度和光线不同，怎样判断两张照片仍然相似？第二，“海边的日落”是一句话，怎样把它和照片放在一起比较？前一个问题需要图像特征，后一个问题还需要让文字与图像表达相同的含义。

本例把昇腾 310B[^5] 用作局域网相册服务器。在后面的操作实验中，你会从浏览器上传三张图，再分别用中文和英文搜索。完成后，你可以从页面读出使用了哪个模型，解释为什么照片已传完却暂时搜不到，以及为什么同一张图会得到两个不同的分数。首次实验只需开发板和同一局域网内的电脑或手机。触摸屏、ESP32 相框和电子纸用于后面的扩展。

学完本案例，还可以用一张已入库的照片寻找相似图片，设置自动轮播，并根据检索排名和耗时判断哪些环节值得改进。模型迁移和电子纸实验可以在完成浏览器实验后分别选做。

## 神经网络怎样表示照片和文字

假设你想找一张海边日落的照片。手里有一张相似的照片时，可以比较两幅画面的特征。如果只记得“海边的日落”这几个字，网络还得学会把这句话和画面联系起来。下面先跟着一张照片走过 ResNet50，再看 CLIP 怎样把文字引入检索。

### ResNet50 经典相似图

相册用 FAISS 向量检索库为照片建立索引。图1中的 ResNet50 输出 2048 维视觉特征，用于兼容传统“以图搜相似图”模式。它没有文本编码器，也不提供中文/英文语义能力。它必须使用独立 FAISS 文件，不能和任意 CLIP 特征向量 混合。

![ResNet50 相似图结构](./img7/resnet50-search.png){#fig:resnet50_search width=460px .center}

*图1　ResNet50 相似图结构*

ResNet50 的残差块让输入沿捷径传到后面的层，再与卷积分支的输出相加。相册去掉分类头，保留汇聚后的视觉特征。虽然中文模型也用了 ResNet50 骨干网络，单独使用的 ResNet50 没有经过同一个图文投影层，不能直接用中文文本向量查询它的索引。

#### 一张照片怎样变成 2048 个数

相册采用在 ImageNet 上训练的 [TorchVision ResNet50](https://github.com/pytorch/vision/blob/v0.16.0/torchvision/models/resnet.py)。先将照片预处理成 `1×3×224×224` 的张量，四个数依次表示批量、通道、高和宽。图2省略批量，按“高 × 宽 × 通道”标注特征图，方便跟踪画面大小的变化。

![ResNet50 四个残差阶段的空间尺寸和通道数](./img7/rn50-stages.png){#fig:rn50_stages width=500px .center}

*图2　ResNet50 四个残差阶段的空间尺寸和通道数*

第一层用步幅为 2 的 7×7 卷积提取边缘、纹理等局部特征，最大池化再把每边缩短一半。接下来的四组残差块分别有 3、4、6、3 个瓶颈块。后三组的首块都把宽和高减半，同时增加通道数。越往后，每个位置对应原图中的区域越大，网络可以把海浪的纹理、地平线和天空的色彩组合起来。

最后一张特征图有 2048 个通道。对每个通道的 7×7 个数求平均，就得到 2048 个数。全局平均池化保留了各通道的平均响应，也丢失了精确的位置。两张照片即使构图略有变化，仍可能排在一起。

[ResNet50 的名称](https://arxiv.org/abs/1512.03385)沿用分类网络的计数方法。16 个瓶颈块各有 3 层卷积，加上开头的卷积和末尾的全连接分类层，共 50 层。相册取分类层之前的结果，因此能比较两张照片，而无须先给它们指定类别。

#### 残差块的两条路径怎样相加

给定输入 $x$，主分支学习需要补充的特征 $F(x)$，捷径分支传递 $S(x)$。两路在对应位置相加，再用 ReLU 把负值截为零，得到 $y=\mathrm{ReLU}(F(x)+S(x))$。当主分支的输出接近零时，已有的非负特征仍能沿恒等捷径传下去。反向传播时，梯度也可以通过这条短路径传回前层。

![残差块中的恒等捷径与投影捷径](./img7/rn50-shortcut.png){#fig:rn50_shortcut width=500px .center}

*图3　残差块中的恒等捷径与投影捷径*

看图3的上排，两路的高、宽和通道数完全相同，可以逐元素相加。下排从第一组进入第二组，主分支在 3×3 卷积中用步幅 2 降采样。捷径也要用步幅 2 的 1×1 卷积，把 256 个通道变为 512 个，才能对齐。若只有通道数改变，捷径的步幅取 1。

#### 瓶颈块为什么先降维再升维

图4展开了第一组中保持形状不变的一个瓶颈块（Bottleneck）。1×1 卷积在每个位置组合通道，3×3 卷积负责联系相邻位置。三层卷积后都有批归一化，前两层紧接 ReLU，第三层等到两路相加后再做激活。

![瓶颈块内的通道压缩、空间卷积和通道恢复](./img7/rn50-bottleneck.png){#fig:rn50_bottleneck width=500px .center}

*图4　瓶颈块内的通道压缩、空间卷积和通道恢复*

只算卷积核的权重，直接做一次 256 通道到 256 通道的 3×3 卷积需要 $9\times256^2=589824$ 个数。瓶颈块只需 $256\times64+9\times64^2+64\times256=69632$ 个。在相同输出尺寸下，每个位置的乘加次数也随之减少。这样就能把大部分空间卷积放在较窄的通道上完成。

### CLIP 的共同向量空间

[CLIP](https://arxiv.org/abs/2103.00020) 的全称是对比语言与图像预训练。图5画的是 MobileCLIP-S0 和 Chinese-CLIP RN50 共有的双编码器结构。相册部署这两套图文模型和前面的 ResNet50，共有三个图像编码器和两个文本编码器，对应五个 OM 文件。

![CLIP 双编码器把图像和文字投影到共同空间](./img7/clip-pair.png){#fig:clip_pair width=500px .center}

*图5　CLIP 双编码器把图像和文字投影到共同空间*

CLIP 使用图像编码器和文本编码器把两个模态投影到同一个向量空间。图像查询先编码成向量，文本查询也编码成向量，二者做 L2 归一化后用内积计算余弦相似度。相似度高表示模型训练中认为图像和文本语义更接近。

例如，图库里有海滩、汽车和树林。搜索“落日下的海滩”时，程序只需编码这一句话，再和已经保存的图像向量比较。即使照片没有人工标签，也能按画面内容排序。第一次上传较慢，原因之一就是系统需要为新照片计算这些向量。

#### 图文配对怎样教会网络检索

训练 CLIP 时，图像编码器和文本编码器分别处理一批照片和描述。模型计算每张照片与每句话的相似度，通过对比学习提高配对图文的相对得分。例如，“海边的日落”应该比“林间小路”更接近一张海滩晚霞照片。训练结束后，即使图库里没有保存这句话，模型仍可以用它查找照片。

![每行是一张照片，每列是一句描述，对角线为原始配对](./img7/clip-batch.png){#fig:clip_batch width=500px .center}

*图6　三对训练样本组成的图文相似度矩阵*

图6中，$s_{ij}$ 表示第 $i$ 张照片与第 $j$ 句描述的相似度。横读第一行，给海滩晚霞照选描述，目标是让 $s_{11}$ 高于 $s_{12}$ 和 $s_{13}$。竖读第一列，给“海边日落”选照片，目标是让 $s_{11}$ 高于 $s_{21}$ 和 $s_{31}$。其余两对样本也这样训练。

训练时先用相似度除以温度参数，再分别按行和按列用 Softmax 转成概率。温度越低，同样的分差对概率的影响越大。两个方向的交叉熵损失取平均后，共同更新两路编码器。图中未配对的样本充当负样本，但同一批里也可能有两张都符合“海边日落”的照片。实际搜索时，几张相关照片完全可以同时排在前面。

#### Transformer 怎样读懂一句话

“海边的日落”和“海边的日出”只差一个字。文本编码器先把句子切成词元，用编号查出每个词元的向量，并加入位置信息。图7以 MobileCLIP 的一个 Transformer 编码层为例，说明各位置怎样交换信息。

![采用前置层归一化的 Transformer 编码层](./img7/clip-transformer.png){#fig:clip_transformer width=500px .center}

*图7　采用前置层归一化的 Transformer 编码层*

自注意力把每个位置的向量分别映射为查询、键和值。以“日落”对应的位置为例，它的查询与各位置的键做内积，经缩放和 Softmax 得到权重，再对各位置的值加权求和。多个注意力头各自计算一组权重，合并后，每个位置都带有上下文信息。

图7第一个加号把注意力输出加回输入。前馈网络再对每个位置单独做通道变换，第二个加号保留前一步的结果。层归一化调整单个位置各通道的数值分布。这里用到的残差连接与图3原理相同。后面中文分支的 BERT 编码层把层归一化放在残差相加之后。

### 为什么能按相似度排序

设图像向量为 $x$，文本向量为 $y$。先把每个向量除以自己的长度，再计算内积，就得到余弦相似度。

$$
s(x,y)=\frac{x^\mathsf{T}y}{\lVert x\rVert_2\,\lVert y\rVert_2}
$$

例如，查询向量是 $(1,0)$，两张照片的单位向量分别是 $(0.8,0.6)$ 和 $(0.6,0.8)$。内积分别为 0.8 和 0.6，第一张排在前面。实际模型的向量有几百到几千维，计算方法相同。FAISS 是向量检索库，能从大量照片中找出内积最大的若干项。

不同的训练数据和投影层形成不同的向量空间。相册按模型 ID 选择编码器和索引，分别排序，不直接相加三个模型的分数。

## 三种检索网络的结构与用途

读下面的结构图时，先沿着箭头找出输入、编码器和输出向量，再看网络从哪个位置取出代表整张图或整句话的特征。两套 CLIP 模型都能把图像和文字放在一起比较，但它们提取和汇总特征的方法不同。

### MobileCLIP-S0 英文检索

MobileCLIP-S0[^1] 面向英文和通用语义，图像输入固定为 `1x3x256x256`，文本输入固定为 `1x77`，输出向量为 512 维。图像和文本组件分别导出 ONNX，再分别转换成 OM。

![MobileCLIP 编码结构](./img7/mobileclip-encoding.png){#fig:mobileclip_encoding width=500px .center}

*图8　MobileCLIP 编码结构*

#### MCi0 在哪里使用自注意力

图8给出两条分支的接口。图9上面两排展开图像编码器 MCi0，按照[本例使用的网络定义](https://github.com/apple/ml-mobileclip/blob/aecfb5453d022e9deff12f81a150ea8f35194baa/mobileclip/models/mci.py)标出各阶段的块数。输入照片先经两次步幅为 2 的卷积，从 256×256 缩小到 64×64。

![MobileCLIP-S0 的 MCi0 图像分支与 MCt 文本分支](./img7/mobileclip-branches.png){#fig:mobileclip_branches width=500px .center}

*图9　MobileCLIP-S0 的 MCi0 图像分支与 MCt 文本分支*

前三个阶段分别堆叠 2、6、10 个 RepMixer 块。块内用逐通道卷积混合邻近位置的信息，再用前馈网络组合通道。最后一个阶段改用两个自注意力块，此时只剩 8×8 个位置。每个头只需计算 $64\times64$ 个位置之间的分数。如果在 64×64 的特征图上做同样的全局注意力，每个头就要计算 $4096\times4096$ 个分数。

这样的安排让网络先提取海面波纹等局部信息，再联系画面中相距较远的海面和天空。末端把通道数从 512 扩展到 1024，经全局平均池化和线性投影，得到 512 维图像向量。

#### MCt 从哪个位置取出句向量

沿图9下排读，英文查询 `sunset by the sea` 先按字节对编码切分成词元，加上起止标记，按 77 个位置组织输入。77 包括特殊标记和补齐的位置，不能直接当作英文单词数。

[MCt 文本编码器](https://github.com/apple/ml-mobileclip/blob/aecfb5453d022e9deff12f81a150ea8f35194baa/mobileclip/text_encoder.py)在四层 Transformer 的前后各放一个 RepMixer 块，先后混合相邻词元的信息。每层 Transformer 有 8 个注意力头，隐藏宽度为 512，前馈层先扩展到 2048 维再回到 512 维。这里没有限制只能看前文的因果掩码。最后取结束标记所在位置的特征，经投影得到 512 维文本向量。

#### 训练时的多条分支怎样合并

[MobileCLIP](https://arxiv.org/abs/2311.17049) 使用结构重参数化来简化推理。图10以一个输入输出通道数相同、步幅为 1 的多分支卷积为例。上排的 BN 表示批归一化。训练完成并固定统计量后，BN 对每个通道只做缩放和平移，可以并入卷积核与偏置。

![多分支卷积在推理前的等价合并](./img7/mobileclip-fusion.png){#fig:mobileclip_fusion width=500px .center}

*图10　多分支卷积在推理前的等价合并*

把 1×1 卷积核放在 3×3 的中心，四周补零。恒等映射也可以写成卷积核，只在对应通道的中心放 1。折入各自的 BN 后，将三个卷积核和三组偏置分别相加，就得到下排的一次卷积。激活函数仍放在求和之后。若各分支先做非线性激活，就不能照此合并。

这也解释了为什么在导出的网络中会看到单个融合卷积。合并针对具备等价关系的局部分支，图9中的自注意力和另外一条文本分支仍然需要保留。

### Chinese-CLIP RN50 中文检索

Chinese-CLIP RN50[^2] 面向中文语义，图像输入固定为 `1x3x224x224`，文本输入固定为 `1x52`，输出向量为 1024 维。中文分词器 使用 BERT 风格的 `vocab.txt`、`[CLS]`、`[SEP]`、`[PAD]` 和 `[UNK]` 等特殊标记。读取词表时要按原文件逐行保留编号，跳过空行可能使后续编号错位。

![Chinese-CLIP 编码结构](./img7/chinese-clip-encoding.png){#fig:chinese_clip_encoding width=500px .center}

*图11　Chinese-CLIP 编码结构*

中文文本先由分词器转换为编号，文本编码器结合上下文计算特征。图像分支用 ResNet50 提取视觉特征。两条分支经过各自的投影层后，输出相同维度的向量。这里的 52 表示文本输入序列的长度，1024 表示输出向量的维度。

#### 改进的 RN50 怎样汇总画面

图11中两条分支的输出都是 1024 维。把图12的图像分支和图2对照，可以看到 [Chinese-CLIP 的改进残差网络](https://github.com/OFA-Sys/Chinese-CLIP/blob/31863c707501bf1605d36842f43deb78793dbc5d/cn_clip/clip/model.py)保留了四组残差块，改变了开头的卷积、降采样方式和末端的池化。

![Chinese-CLIP RN50 的注意力池化与中文 RBT3 编码](./img7/cnclip-branches.png){#fig:cnclip_branches width=500px .center}

*图12　Chinese-CLIP RN50 的注意力池化与中文 RBT3 编码*

入口连续做三次 3×3 卷积，通道数依次为 32、32、64，接平均池化后得到 56×56×64 的特征图。需要降采样的残差块先在原分辨率上完成 3×3 卷积，再用平均池化缩小尺寸。这样可以在减少采样点之前先汇总邻域信息。

末端把 7×7 的特征图展开为 49 个位置，每个位置有 2048 个数。把这 49 个向量的均值放在序列开头，加上位置嵌入，得到 50 个位置。注意力池化用首位置的查询对各位置加权，取首位置经输出投影后的 1024 维向量。与图2中每个位置固定占 $1/49$ 相比，这里的权重会随画面改变。计算权重时只用照片，因此上传时就能算好，搜索时无须再输入原图。

#### 中文分支为什么取首位置

以“海边的日落”为例，分词器在词元前加 `[CLS]`，末尾加 `[SEP]`，用 `[PAD]` 补到 52 个位置。遇到词表无法表示的词元时使用 `[UNK]`。输入编号决定了查找词表中的哪一行，换用另一套词表即使长度相同，也可能让网络读到完全不同的内容。

本例采用 [RBT3 的三层配置](https://github.com/OFA-Sys/Chinese-CLIP/blob/31863c707501bf1605d36842f43deb78793dbc5d/cn_clip/clip/model_configs/RBT3-chinese.json)。每个位置用 768 维向量表示，每层有 12 个注意力头，前馈层的中间宽度为 3072。双向自注意力让开头的 `[CLS]` 汇集全句的信息，掩码排除补齐的位置。最后取出这个位置的 768 维特征，投影到 1024 维。[中文图文对比训练](https://arxiv.org/abs/2211.01335)让它能与同一模型的照片向量比较。

### 同一张照片该查哪个索引

图13把三条路径放在一起。手里有一张参考照片，想找画面相似的照片，可以选 ResNet50。输入英文 `sunset by the sea` 时用 MobileCLIP-S0，输入“海边的日落”时用 Chinese-CLIP RN50。图片自动模式默认用 MobileCLIP-S0，想比较两种以图搜图的结果，需要手动切换模型。

![三种检索网络的输入、特征汇总方式和独立索引](./img7/album-encoder-choice.png){#fig:album_encoder_choice width=500px .center}

*图13　三种检索网络的输入、特征汇总方式和独立索引*

截取 ResNet50 向量的前 1024 个数，能用来做中文检索吗？普通 ResNet50 学的是区分图像类别，中文模型还要学会让配对的图文在同一空间内靠近。即使把维度改成相同的数，向量各分量的含义也对不上。要让一张新照片能被两种语言搜到，入库时就要分别计算两套图像向量。

#### 模型规模和图库占用怎样估算

先看模型本身。按本例五个 ONNX 文件中单精度浮点初始化张量的元素数统计，ResNet50 特征网络约有 2348 万个数。MobileCLIP-S0 图像和文本分支分别约有 1135 万和 4243 万个，Chinese-CLIP RN50 分别约有 3837 万和 3867 万个。这个统计包含导出时保留的常量，卷积也可能已合并，因而与训练时的可学习参数量有差别。

文本模型为什么能存这么多参数，却不一定比图像模型慢？仅 MobileCLIP-S0 的词嵌入表就有 $49408\times512$ 个数，每次查询只需按输入编号取出相应的行。图像卷积核虽然由许多位置共享，却要在整幅特征图上反复计算。实际耗时还受算子实现和数据搬运影响，下一节将分别测量五个编码器。

再看每张照片新增的存储量。按单精度浮点数每个占 4 字节计算，512、1024 和 2048 维向量分别占 2、4 和 8 KiB。若一万张照片各存三种向量，单份向量数据约占 $10000\times14/1024\approx136.7$ MiB。原图、缩略图、数据库中的额外副本和索引管理开销还要另算。

## 神经网络的检索效果与推理性能 {#album-model-results}

### 在 500 张照片中能否找到目标

只有一张照片时，任何查询都无法体现排序能力。使用 COCO-CN 图库[^3] 时，检索就要从 500 张照片中选出最相关的几张。中文和英文各有 20 条查询。评测脚本把前 K 张中至少有一张相关照片记为一次命中，再除以查询总数，得到本例的 Recall@K。

![同一图库中中英文查询的前 K 项命中率](./img7/album-recall.png){#fig:album_recall width=510px .center}

*图14　同一图库中中英文查询的前 K 项命中率*

中文查询有 16 条在第一名命中，扩大到前三名时有 19 条命中。剩下的“桌子”在前五名中才命中。英文查询有 18 条在第一名命中，前三名覆盖了全部 20 条。两组查询的 Recall@3 分别为 95% 和 100%，都超过预设的 80%。每组只有 20 条，一条查询就会改变 5 个百分点，不能据此断定哪种语言的模型普遍更好。

### 8T 上的图像和文本编码耗时

两份性能记录中的芯片型号均为 Ascend310B4（8T），使用相同的 500 张图库清单。每个项目单线程预热 20 次，随后每轮计时 100 次，共 3 轮。将 300 个耗时从小到大排列，P50 表示中位数，P95 表示约 95% 的请求能在这个时间内完成。

![8T 上图像与文本编码的耗时中位数](./img7/album-p50.png){#fig:album_p50 width=510px .center}

*图15　8T 上图像与文本编码的耗时中位数*

第一次测量中，MobileCLIP 编码一张图片的中位耗时为 55.90 ms，编码一句英文为 12.57 ms，使用已有向量在 FAISS 中查找前三项只需 0.41 ms。上传时先保存图像向量，用户下次输入文字时就省去了对整批照片重新编码的时间。

![8T 上图像与文本编码的第 95 百分位耗时](./img7/album-p95.png){#fig:album_p95 width=510px .center}

*图16　8T 上图像与文本编码的第 95 百分位耗时*

第一次测量中，Chinese-CLIP 和 ResNet50 的图像编码 P50 分别为 39.61 ms 和 31.47 ms。ResNet50 的图像编码用时较短，但它不能处理文字查询。选择模型时，先看输入类型和检索效果，再比较完成同一任务需要多长时间。

### 用三张练习图复测两个板型

同一张照片在两块板上得到的向量是否都接近原模型的输出？我们用同一组 ONNX，分别在 8T 上运行针对 Ascend310B4 编译的 OM，在 20T 上运行针对 Ascend310B1 编译的 OM。两块板均使用 CANN 8.0.0 和 Python 3.9.25。

三个图像编码器各处理三张练习图和四张固定种子的合成图，两个文本编码器分别处理一条英文和两条中文查询。每块板共比较 24 对 ONNX 与 OM 输出，最低余弦相似度均约为 0.999961，高于 0.995。这个数值表示同一输入经转换前后得到的向量方向很接近。能否搜到目标照片，还要看它在图库中的排名。

图17只测编码耗时。图像分支反复编码红黄图，文本分支分别编码 `yellow and red geometric artwork` 和“黄色和红色的几何图形”。每项采用单线程，预热 20 次后计时 3 轮，每轮 100 次。

![两种板型上三个图像编码器和两个文本编码器的耗时](./img7/album-class-model.png){#fig:album_class_model width=510px .center}

*图17　8T 与 20T 原生模型的图像和文本编码耗时*

以 MobileCLIP 为例，8T 和 20T 编码红黄图的 P50 分别为 34.57 ms 和 35.82 ms，编码英文查询则分别为 12.58 ms 和 9.22 ms。照片入库时要做图像编码，输入关键词时只需编码文字并查找已有向量。两种操作用到的网络不同，不能按板卡的标称算力推算等待时间。检索质量见前面的 500 张图库实验，查找向量和返回结果的耗时见[程序测试](#album-api-timing)。

## 模型迁移与转换精度测试

模型在开发板上运行前，要把 ONNX 转换成适合目标芯片的 OM。如何判断转换后模型仍然可用？先比较同一输入的输出向量，再检查检索排名，最后测量耗时。下面以 MobileCLIP 的图像编码器为例。

### 从训练权重到板端模型

图18上排是开发电脑上的离线导出，下排是目标开发板上的编译和检索。先核对训练权重（checkpoint）和配套分词器（tokenizer）的版本，再把编码器导出为每次处理一个样本的 FP32 ONNX 模型。分词器文件随模型一起部署，文本查询时由程序用它把句子转换成词元编号。

![智能相册模型转换与部署流程](./img7/album-model-deploy.png){#fig:album_model_deploy width=500px .center}

*图18　智能相册模型转换与部署流程*

沿右侧箭头读到下排。开发板用 ATC 将 ONNX 编译为本机使用的 OM。相册通过 PyACL 调用 ACL，在 NPU 上把图片或文字编码成向量，再交给 FAISS 查找相似照片。已下载对应板型原生模型包的读者可以直接使用包内的 OM，只有更换模型或复现转换实验时才需要重新编译。

导出时要记录输入名称、形状、数据类型、输出维度和 ONNX 的 SHA-256。相同的 ONNX 可以针对不同芯片分别编译。8T 的 ATC 参数用 `--soc_version=Ascend310B4`，20T 用 `--soc_version=Ascend310B1`。两者都用 `--precision_mode=allow_fp32_to_fp16`。检查模型时，先对照芯片型号和转换目标，再核对 OM 的 SHA-256。仅看文件名无法区分两套模型。

310B 板端内存有限，本例将 ATC 转换限制为单线程，不添加 swap 或编译缓存。检查转换环境时，按用途核对以下设置。

- 编译核心数设为 `MAX_COMPILE_CORE_NUMBER=1`。
- 关闭并行编译，逐项检查下面三个变量。
  - `TBE_PARALLEL_COMPILER=0`
  - `ASCENDC_PAR_COMPILE_JOB=0`
  - `TILINGKEY_PAR_COMPILE=0`
- 限制计算库线程数，设置 `OMP_NUM_THREADS=1` 和 `OPENBLAS_NUM_THREADS=1`。

转换器只在旧版 ATC 提供相应参数时使用 `--enable_graph_parallel=0` 关闭并行图编译。CANN 8.x 的 `--ac_parallel_enable` 控制动态形状执行阶段的 AI CPU 与 AI Core 并行，不能用它控制 ATC 编译并行度。

MobileCLIP 和 Chinese-CLIP 的文本编码器接收 `int64` 词元编号。排查输入错误时，先核对分词器产生的数组类型、长度和模型的输入字节数。若更换为 `int32` 输入，需要重新导出和验证模型，并同步更新分词器输出、ACL 输入检查和校验值。

准入脚本先验证 ACL 初始化，再验证输入字节数、dtype、输出字节数、维度和有限值，最后比较 ONNX 与 OM 的归一化向量，余弦相似度门槛为 `0.995`。只有 `models/registry.json` 中 hash 一致且 `status=admitted` 的 OM 才会被服务加载。

### 目标 SoC 与运行时版本

MobileCLIP 的 OM 绑定 ATC 转换时指定的 `--soc_version`，不能默认跨不同 310B SoC 通用。当前服务只使用与目标板卡匹配、已通过验证的 OM。若更换板卡或 CANN 运行时，必须在新环境重新执行 ONNX 输入输出格式、ATC、ACL 数值和检索验证；旧板的测量结果不能代表新环境。

`npu-smi info` 用于记录板卡、驱动和固件字段；固件字段无法读取时原样记录，不从驱动版本推断。CANN Toolkit/ATC、板端 Runtime/PyACL、驱动和 NPU 固件必须按厂商兼容矩阵配套。版本升级应先查官方说明，再在隔离目录验证，不覆盖正式使用的 OM、注册表或索引。

### 选择性 FP32/FP16 与误差定位

**先检查送入网络的图片。** MobileCLIP 接收的 RGB 像素值在 0 到 1 之间。把含负值的正态随机数直接当作像素送入网络时，两块板上的 ONNX 与 OM 输出余弦相似度都只有 0.2135。保持模型不变，用固定种子生成 8 位图片，再按相册的流程转换颜色通道并除以 255，两块板的余弦相似度都达到 0.999989。前一种输入超出了相册的像素范围。遇到这种差异，先用实际照片复查，再决定是否需要调整计算精度。

`allow_fp32_to_fp16` 是一种转换许可，不是“整张图强制 FP16”。图像浮点输入和 embedding 输出仍按
FP32 ONNX 输入输出格式处理；文本 token 输入是 `int64`。ATC 会在允许的节点上选择 FP16 实现，未被转换或被
`keep_dtype` 白名单保护的节点仍可沿用 FP32。这个区别很重要：MobileCLIP
图像分支当前正式使用的 OM 的组件级策略是 `allow_fp32_to_fp16`，并已采用 C0 的零节点 FP32
白名单。此前的 `must_keep_origin_dtype` OM 及其 `mobileclip_s0_image_keep_dtype.cfg` 仅保留为
诊断和候选节点清单。MobileCLIP 文本、Chinese-CLIP 两个分支和 ResNet50 图像分支使用模型级
`allow_fp32_to_fp16`。详细的命令、清单和证据字段见
[模型流水线与 NPU 准入](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/05-models-and-npu.md)。

诊断的基本方法是比较同一输入在 ONNX 参考执行器和候选 OM 各中间输出的方向，而不是只看最终
embedding。现有诊断报告在 `network.4` 的加法节点记录余弦 `0.9994069`，在
`network.5/proj/proj.0/lkb_reparam/Conv` 记录 `0.7932538`；同一分组还出现 SE `Sigmoid`
`0.7223154`、主乘法 `0.2903332` 和 `proj.1` 卷积 `0.5836687`。另一次诊断的
`network.5/proj/proj.1/activation/Mul_1` 为 `0.2216825`，最终 embedding 为 `0.2551974`。
这些数字来自诊断图的单个输入，是误差传播线索而不是因果证明。一次整组件 `force_fp32` 候选也
记录了 `0.4368718` 的失败，因此“全部 FP32”并不能被当作自动修复。

选择性精度扫描按从小到大的白名单逐级验证：

**表1　MobileCLIP不同精度配置的实测**

| 候选 | FP32 保留范围 | 本次结果 |
| --- | --- | --- |
| `C0` | 空白名单 | 通过，选为正式使用的 OM |
| `C1` | `network.5/.../lkb_reparam/Conv` | 通过，因 C0 更快而未采用 |
| `C2` | `C1` 加 SE 的池化、两层卷积、激活、门控和乘法 | C0 已满足门槛，未执行 |
| `C3` | `C1` 加 GELU/`Erf`、主乘法链和 `proj.1` 卷积 | C0 已满足门槛，未执行 |
| `C4` | `C2 + C3`，再保护两组注意力 `MatMul`/`Softmax` 和 head `MatMul` | C0 已满足门槛，未执行 |

候选模型的流程如下。候选 OM、keep-dtype 文件和报告必须位于独立的
`reports/precision_sweep/mobileclip_s0_image_precision/<candidate>/` 目录，不能覆盖正式使用的 OM、注册表、SQLite、FAISS 或既有
准入报告。

![混合精度配置的验证与选择](./img7/precision-selection.png){#fig:precision_selection width=500px .center}

*图19　混合精度配置的验证与选择*

每个候选需要 32 张按 `image_id` 固定的 COCO-CN 图片和种子 `310` 至 `313` 生成的 4 张确定性
uint8 BGR 合成图；合成图也必须经过生产的 `NpuEmbeddingBackend.preprocess_image`，而不是直接把
标准正态张量送入模型。输出必须是 512 维有限向量，36 次归一化余弦全部达到 `0.995`。随后在临时
索引中重建 500 张图库，以同轮正式使用的 OM 比较既有 20 条英文查询的 Recall@1/3/5；临时向量和索引在
报告完成后删除。最后在 `Ascend310B4` 板端以单线程、20 次预热、100 次计时、3 轮重复测量 P50/P95。

每次候选实验都必须把板卡型号、CANN 版本、ONNX/OM SHA-256、ATC 日志、36 个数值样本、
500 张图库 Recall@1/3/5 和三轮 P50/P95 写入独立报告。只有当前报告同时通过数值、检索和性能门槛，
候选才可以进入注册表；没有报告支撑的数字在教程中一律不预填。`Health: Alarm` 只作为诊断字段，
不能单独改变准入结论。候选实验的临时向量和索引在报告完成后删除。

## 智能相册的程序架构

### 照片从哪里来，又显示在哪里

传统电子相册只会按文件名或固定顺序轮播。Case7 要解决的是一个更完整的问题：照片由手机上传到局域网服务器，服务器在 Ascend 310B 上建立语义索引，再根据中文/英文查询、日期、天气和最近显示历史选择合适照片；同一份选择结果既服务开发板上的 10 寸触摸屏，也服务已登记的 Waveshare ESP32-S3-PhotoPainter 和 Seeed Studio reTerminal E1002 两类 ESP32 电子纸终端。当前已有的实机记录按设备分别标注，不能把一台设备的历史结果当作另一台已验收。Orange Pi 的 SPI/GPIO 直连微雪 E6[^4] 是独立的本机输出路径，不是第三种可注册 ESP32 相册。

下面的架构图展示手机、触摸屏和远程终端如何共享 310B 上的 FastAPI、索引和 NPU 资源。

![智能相册系统架构](./img7/album-system.png){#fig:album_system width=500px .center}

*图20　智能相册系统架构*

因此，Case7 不是单独的“图片分类脚本”，而是一条端到端链路：

1. **照片进入**：手机上传或扫描目录，经过内容 hash、解码、尺寸和路径安全检查；
2. **照片理解**：NPU 图像编码器生成归一化 embedding，SQLite 保存元数据，FAISS 保存逐模型检索结构；
3. **照片选择**：中文/英文文本查询、相似图查询和日期/天气智能选图使用相应模型空间；
4. **照片显示**：FastAPI 静态页面、JPEG 设备接口和 E6 dry-run 使用同一个选择状态；
5. **设备协同**：ESP32 通过能力握手、manifest、ETag 和按需 content 获取照片。

生产服务只接受已准入的 Ascend OM，不回退 CPU/PyTorch 推理。CPU 负责图像解码、OpenCV Haar 人数计数、FAISS、JPEG/E6 准备和离线 ONNX 数值参考。

### 照片入库和查询

沿着图中的两条路径读。上传时，服务器先把照片转换成特征向量（embedding）并保存。查询时，服务器只需计算查询内容的向量，就能和已有的照片向量比较。自动轮播还会考虑拍摄时间、天气和最近显示过的照片。

![相册数据处理流程](./img7/album-data.png){#fig:album_data width=500px .center}

*图21　相册数据处理流程*

### 自动路由

同一张日落照片，用“海边的日落”和 `sunset by the sea` 搜索，为什么会查到两个不同的索引？图22从查询类型和模型设置开始，展示服务如何选择编码器。

![文字与图片查询的模型选择流程](./img7/album-query-routing.png){#fig:album_query_routing width=500px .center}

*图22　文字与图片查询的模型选择流程*

自动模式下，查询词中只要含有中日韩字符，服务就选 Chinese-CLIP。其余文字和图片查询默认用 MobileCLIP。手动选择时，服务会核对模型是否可用、能否处理当前输入。例如，ResNet50 可以处理参考照片，不能处理文字。

### 参考实现与工程取舍

本案例参考了 Andy 的个人图像搜索实践和 `atarss/clip-image-search`。博客展示了一个很重要的工程事实：图片检索不是“把图片文件名交给搜索框”，而是先递归导入照片、提取图像向量和尺寸等元数据，再用归一化向量做相似度排序；同模态图像查询的分数通常高于跨模态文字查询，分数只能用于同一模型空间内排序，不能跨模型直接比较[^7]。上游仓库的实现把文件导入、CLIP 编码、元数据保存和查询服务拆成两个阶段，并在查询时先按 `width`、`height`、扩展名等字段过滤 MongoDB，再按批次计算余弦相似度[^8]。

Case7 保留这条数据流，但替换了不适合 310B 服务器的组件：

**表2　智能相册与参考实现的差异**

| 参考项目做法 | Case7 实现 | 取舍原因 |
| --- | --- | --- |
| OpenAI CLIP 常驻 PyTorch | 已准入 MobileCLIP/Chinese-CLIP OM，经 PyACL 串行执行 | NPU 是生产推理边界，CPU 不作 fallback |
| MongoDB 保存图片和向量 | SQLite 保存照片元数据与 embedding，FAISS 保存检索缓存 | 减少常驻服务，保留可审计的单文件真源 |
| 导入时可复制到 hash 目录 | 上传原图放在独立的图库目录，SHA-256 去重 | 防止个人照片混入发布目录，原图生命周期可控 |
| 查询时拉取全部向量并分块计算 | 无筛选时使用每模型 `IndexIDMap2(IndexFlatIP)`；有筛选时先 SQLite 预筛选再计算候选内积 | 兼顾常用路径延迟和元数据过滤正确性 |
| 早期网页 Demo | 原生 FastAPI 与触摸屏/手机页面 | 当前服务同时支持本机显示和 ESP32，不依赖额外 UI 运行时 |
| OCR 作为后续实验 | 本版本不自动 OCR、不生成手工标签 | 不把未准入的 CPU 模型混入 NPU 相册主链路 |

因此，本案例借鉴的是可验证的检索分层和元数据预筛选思想，不复制 MongoDB 或未经准入的 OCR。`photo_index.py` 的 `search_vector()` 在带有尺寸、格式或人数条件时先构造候选集合，再进行归一化内积；没有条件时仍直接查询 FAISS。两条路径都返回相同的 `SearchResult` 格式，前端只需要消费照片 ID、文件名和分数。

> **边界：** 上游仓库的 README 将 FAISS、EXIF 和多语言列为 TODO；Case7 已经分别用 FAISS、SQLite/EXIF 和双语模型实现，但这不表示上游项目已经提供这些能力，也不表示两个项目的模型权重或分数可以互换。

### 网络结构与请求处理

手机、触摸屏和PhotoPainter通过FastAPI访问相册服务。智能选图器读取SQLite中的照片信息和显示版本，使用NPU模型做语义排序，并定时刷新天气。按需渲染器为触摸屏和PhotoPainter生成JPEG，为微雪E6保留按需渲染路径。

![局域网相册客户端、FastAPI、索引及NPU的连接关系](./img7/network-architecture-textbook.png){#fig:network_architecture width=510px .center}

*图23　智能相册的网络结构。*

### 工程代码导读

**表3　智能相册工程模块与职责**

| 模块 | 职责 |
| --- | --- |
| `app.py` | FastAPI 入口、上传、搜索、配置、显示和设备 API |
| `server_config.py` | 配置默认值、类型校验、revision 和原子写入 |
| `model_registry.py` | 候选清单、生产注册表、文件 hash 和准入状态 |
| `embedding_backend.py` | ACL 资源、固定输入输出格式、tokenizer 和模型切换锁 |
| `photo_index.py` | SQLite 元数据、旧索引迁移、逐模型 FAISS 和增量更新 |
| `smart_selector.py` | 日期、天气、兼容元数据、语义排序、时隙和显示历史 |
| `display_policy.py` | PhotoPainter 策略、cron、渲染、ETag 组成和 JPEG 限制 |
| `epaper_display.py` | E6 旋转、裁剪、量化、打包和 periphery 协议 |
| `web/` | 原生静态触摸屏/手机 UI，不需要额外前端构建运行时 |
| `scripts/` | 模型、COCO-CN、部署、服务、kiosk 和性能脚本 |

### 照片、向量与显示记录

`photos` 保存原图生命周期，关键字段包括 `id`、`filepath`、`filename`、`sha256`、`size_bytes`、`mtime`、`available`、`width`、`height`、`mime_type`、`capture_time`、`capture_time_source`、`upload_time`、`tags`、`face_count` 和 `deleted_at`。课堂实例在 `workspaces/case7/<板型>/<版本>/library/` 下保存照片。`imports/` 保存原图，`.upload-tmp/` 存放上传临时文件。旧版 `shared/photos/` 用于兼容读取。照片与程序目录分开。其中 `tags` 只保留为旧数据库迁移兼容元数据；常规上传不要求或写入手工标签，当前工程也没有部署自动图像标注模型。

`embeddings` 使用 `(photo_id, model_id)` 作为主键，保存维度和归一化向量。每个模型有独立的 `IndexIDMap2(IndexFlatIP)`，FAISS 的 ID 就是 SQLite 的 `photo_id`，因此不会把不同模型空间混合。

`display_state` 和 `display_history` 保存本机触摸屏、两个 PhotoFrame profile 与本机 E6 输出的当前照片、暂停状态、时隙、策略 revision、selection revision 和最近 12 张历史。`jobs` 保存手机上传后的串行索引进度。

### 统一端口约定

Case7 的 310B 服务统一使用 `7860`：手机、10 寸触摸屏、ESP32 的 PhotoFrame 图片 URL、
`curl` 示例和教学部署命令均写作 `http://<BOARD_IP>:7860/`。这是普通用户进程可直接
监听的非特权端口，避免为了 80 端口修改 Linux 权限、CANN 环境或额外部署代理。

ESP32 与 310B 是两个不同的 HTTP 服务：ESP32 自身的控制页面为
`http://<ESP32-IP>/`，其默认端口是 80；310B 相册服务器仍为 7860。发布脚本可能短暂使用
一个仅回环可见的 smoke 端口验证候选版本，但该端口不写入设备、不出现在用户操作流程中。

### 上传任务状态机

手机向 `POST /api/photos/upload` 发送照片。服务器接收并保存原图，返回任务编号 `job_id`。文件传完时，任务可能还在图24中的等待阶段。

![照片上传后的任务状态变化](./img7/album-upload-job.png){#fig:album_upload_job width=500px .center}

*图24　照片上传后的任务状态变化*

图中实线表示任务的状态变化，虚线表示浏览器通过 `GET /api/jobs/{job_id}` 查询进度。单线程任务开始运行后，依次解码照片、写入元数据、计算三个模型的图像向量并更新 FAISS 索引。看到 `completed` 时，检查新增、重复和跳过的数量。看到 `failed` 时，先用任务编号查看错误信息。

### 配置与显示状态

`GET/PATCH /api/config` 使用 revision 乐观锁和原子 JSON 写入。手机可以修改时区、轮播、天气坐标、重复抑制、JPEG 参数、E6 参数和文件名水印开关，但不能执行 shell、修改任意系统路径或改变 CANN 环境。显示控制 API 持久化 `select`、`next`、`previous`、`pause` 和 `resume`。

### NPU 运行时与串行资源管理

`embedding_backend.py` 中的 ACL 资源管理器负责管理设备、上下文、执行流和模型。`ModelManager` 按需加载图像或文本 OM。图25以连续两次查询为例，说明第二次查询何时需要切换模型。

![NPU 编码时的模型复用与切换](./img7/album-model-lock.png){#fig:album_model_lock width=500px .center}

*图25　NPU 编码时的模型复用与切换*

连续搜索两句中文时，如果中间没有其他任务切换模型，第二次可以复用已加载的模型。接着改用英文自动搜索时，管理器先释放旧模型，再加载目标模型，避免多个大模型同时占用内存。取得模型、构造输入、执行推理和切换时释放旧模型都由同一把锁保护。

服务的索引任务、ATC 转换和单次 embedding 都是串行的。这样牺牲并发换取可预测的 NPU 内存峰值和板端稳定性。CPU/PyTorch 不作为线上推理的备用方案，因为自动切换到 CPU 会掩盖 OM 缺失、ACL 初始化失败或模型输入输出格式错误；这些错误必须直接返回并写入健康状态。

### 服务启动与请求时序

![NPU 服务启动时序](./img7/album-startup.png){#fig:album_startup width=500px .center}

*图26　NPU 服务启动时序*

### 智能选图怎样利用日期和天气

智能轮播先从图库中找出可用且未删除的照片，再按图27计算每张照片的总分。默认情况下，语义相似度占 60%，日期、月份、星期和时段的匹配程度占 25%，天气与已有标签的匹配程度占 15%。

![智能轮播的三项评分与默认权重](./img7/album-selection-score.png){#fig:album_selection_score width=500px .center}

*图27　智能轮播的三项评分与默认权重*

照片时间优先取 EXIF 中的 `DateTimeOriginal`，缺失时使用上传时间。天气默认来自 Open-Meteo，请求失败时保留最后一次有效结果。历史照片中的兼容标签 `tags` 可以参与天气匹配。新上传的照片不接受手工标签，缺少该项信息时天气得分为零。

自动选图优先取最近 12 张显示记录之外得分最高的照片。如果所有候选都在显示记录中，就从完整排名中取第一张。因此，用三张练习图观察重复抑制时，可以把窗口缩小到两张。

#### 点「下一张」时是否需要重新计算

触摸屏默认每 60 秒自动选图。服务器在空闲时用 Chinese-CLIP 文本编码器生成查询向量，再用 FAISS 查找相关照片。程序按图27的规则排序，把候选照片的编号和得分暂存在内存队列中。图28展示图库中至少有两张可用照片时，手动切图怎样利用这个队列。

![手动切换下一张照片时的候选队列处理](./img7/album-next-photo.png){#fig:album_next_photo width=500px .center}

*图28　手动切换下一张照片时的候选队列处理*

程序跳过已删除、不可用或正在显示的照片。天气、配置或图库发生变化时，旧队列可能失效。队列失效或耗尽时，程序使用已有天气数据重新排序一次。若语义查询出错，程序会记录错误，轮播仍可依靠日期和天气评分选图。此时应检查语义查询状态，单凭画面能切换无法判断 NPU 检索是否正常。

天气在后台按 `weather.refresh_seconds` 更新。点「下一张」「上一张」、从图库点选照片或自动选图时，程序复用已有天气数据。普通电脑网页每 30 秒轮询显示元数据，ETag 未变化时不重新下载 JPEG。电子纸物理刷新使用独立的 30 分钟周期，也可明确设置为 10 分钟。暂停相册会暂停这些自动动作。

手动切图时，控制请求先提交照片编号，浏览器随后按实际视口请求 JPEG。对于高分辨率原图，校正 EXIF 方向、缩放和编码 JPEG 通常比直接从队列取出照片编号更耗时。服务器用 `Image.draft` 提示 JPEG 解码尺寸，不写入缩略图或其他派生缓存。首页不预加载整个图库。打开图库面板后，浏览器才创建网格，按需加载图片并异步解码，减少与主屏渲染的资源争用。

`selection_revision` 在上传、天气变化、配置变化和轮播时隙到达时递增。每个 profile 的 current photo、pause 状态和 history 写入 SQLite，重启后恢复而不是重新随机选择。

### 触摸屏交互设计

触摸屏首页把照片作为第一视觉层，天气卡片和状态信息使用高对比度实体背景。五个首页动作收拢为一个紧凑工具栏；文件名作为同一工具栏内的非交互文本，设置页有“显示文件名水印”开关。8 秒无操作时工具栏和文件名一起淡出，触摸照片唤醒。

底部导航打开图库、智能搜索、上传、设备和设置五个全屏面板。按钮最小高度为 56px，图片网格固定宽高比；1920x1080、1280x800、1024x600 和 400x900 视口均禁止页面横向滚动。

如果开发板同时连接两个 HDMI 输出，X11 会把它们合成一个更宽的虚拟桌面；触摸设备若仍映射到整个桌面，会表现为照片页面没有偏移但点击位置向一侧偏离。Case7 的全屏显示模式在打开浏览器前将 `QDtech MPI1001` 映射到主输出 `HDMI-1`，并在重启或热插拔后重新执行。该输入映射属于显示会话配置，与网页 CSS、照片 EXIF 方向和 NPU 推理无关。

## 硬件连接与软件准备

先将开发板与手机或电脑接入同一受信局域网。浏览器实验只用到下表中的计算、服务、存储和图像处理组件。开发板已有可用的 OM 模型时，无需重新转换。外接屏幕和相框可暂不连接。

**表4　智能相册软硬件组成与职责**

| 层 | 组件 | 在本案例中的职责 |
| --- | --- | --- |
| 计算 | Orange Pi AIpro，Ascend 310B4（8T）或 310B1（20T） | 执行图像和文本 OM |
| 工具链 | CANN 8.x、ATC、PyACL | 转换、加载和执行模型；准入报告记录板端 `version.cfg` 的实际版本 |
| 服务 | FastAPI、Uvicorn、原生 HTML/CSS/JavaScript | 手机、触摸屏和设备 HTTP 接口 |
| 存储 | SQLite、faiss-cpu 1.7.4 | 元数据存储和逐模型向量检索 |
| 图像 | Pillow、OpenCV | 解码、EXIF、尺寸检查和 Haar 人数计数 |
| 显示 | QDtech MPI1001、PhotoPainter、微雪 E6 | 本机管理、六色终端和 E6 协议输出 |

310B 的 NPU 只负责已准入 OM 的推理。相册数据、FAISS 文件、设备状态和配置都留在板端；手机和 ESP32 只通过 HTTP 获取受控结果。

## 用 ChatGPT 或 DSH 做 Vibe Coding 实验 {#启动智能相册}

### 选择自己的实验环境

**课堂共用相册**由教师管理。直接打开教师提供的网址，进入[上传第一组图片](#album-upload)。使用练习图，避免修改全班共用的配置。没有开发板访问权限时，在浏览器中观察上传进度、缩略图和搜索结果即可。

**独立开发板**可以用 ChatGPT 或 DSH 辅助操作。尚未安装相册时，先按[原生模型部署步骤](#album-native-release)准备新版本。选好板卡并确认局域网地址后，再把任务交给助手。最后亲自打开相册，观察上传和搜索结果。

### 用 ChatGPT 检查相册

已有课堂网址时，直接用浏览器打开，无需安装插件。若电脑已配置课程的只读调试插件，在 ChatGPT 中启用「昇腾 310B 调试」，把下面的目标名称换成教师分配的名称。

> 请用 `ascend_probe` 只读检查目标板〈目标名称〉，列出芯片型号、CANN 版本和 PyACL 检查结果。告诉我哪些信息需要再从相册网页确认。如果没有连接开发板，请说明需要我提供哪些结果。

课程的 ChatGPT 调试插件只提供只读诊断。没有插件也可以用普通对话完成下面的实验。若服务尚未启动，请教师开启，或使用有执行权限的 DSH。已有网址时直接进入[核对服务和模型](#album-check)。

### 用 DSH 检查或启动相册

按[附录 4 的操作说明](../appendix/appendix4.md#src-appendix-appendix4-dsh-operation-safety)在 DSH 中打开本项目，启用昇腾调试插件，选择分配给自己的目标板。多块板可能同名，请核对目标编号和地址。以下提示词只用于独立开发板。

> 请先只读检查我选中的开发板，在 `/home/HwHiAiUser/Documents/Ascend310/deployments/case7/` 下核对分配给我的版本（课堂实例为 `8t/album-v1` 或 `20t/album-b1`，自行下载的版本为对应板型下的 `native-v1.0.0`），对照 `models/registry.json` 的 `hardware.soc_version` 和实际芯片型号，告诉我板型、转换目标、版本目录和运行状态。已有服务就沿用。只有确认相册未运行且端口空闲时，才按该版本的部署说明启动它。不要重装环境、覆盖模型、清空图库或停止其他服务。如果缺少文件或没有执行权限，请先说明。返回电脑能访问的局域网网址。

助手返回网址后，在同一局域网的手机或电脑上打开它。默认地址是 `http://<开发板IP>:7860/`。如果能看到「相册还没有可显示的照片」，说明网页已经打开。图库第一次使用时可以为空。控制栏隐藏时，轻触照片即可重新显示。

### 核对服务和模型 {#album-check}

图29上排说明服务怎样准备模型和索引，下排说明请求如何分流。网页能打开时，仍需确认检索用的模型是否可用。

![服务启动、模型与索引检查以及请求分流](./img7/program-flow-textbook-start.png){#fig:program_flow width=510px .center}

*图29　服务启动与请求分流。服务恢复 SQLite、FAISS 和显示状态后，在 `7860` 端口接收请求。*

**使用 ChatGPT 时**，在浏览器中保留相册网址的主机和端口，分别打开 `/api/health`、`/api/models` 和 `/api/index/stats`。例如，相册地址为 `http://<开发板IP>:7860/`，就在末尾加上 `api/health`。只复制状态、模型和计数等必要字段，去掉设备地址、私人文件名和凭据，再发给 ChatGPT。

> 下面是智能相册三个接口的返回片段。请根据我贴出的内容，解释服务是否就绪、使用哪个后端、哪些模型可以使用，并记下照片和向量的初始数量。缺少信息时，请指出还要查看哪个字段。

**使用 DSH 时**，可以让助手直接读取同样的信息。如果当前权限不允许访问接口，也可以按上面的方法手动提供结果。

> 请读取这台板上相册的 `/api/health`、`/api/models` 和 `/api/index/stats`，列出服务状态、推理后端、可用模型、照片总数和每个模型的向量数。保留这些初始计数，等我上传照片后再比较。没有读到的字段请直接说明。

健康接口应返回 `status=ready` 和 `backend=npu`。再看模型列表，确认其中有 MobileCLIP-S0、Chinese-CLIP RN50 和 ResNet50。接下来的上传和搜索会实际用到这些模型。

如果缺少模型，可以继续追问：

> 请核对板型与 OM 是否匹配，再检查图像模型、文本模型、分词文件和模型注册表。若提示找不到 `acl`，检查服务进程使用的 `ascend` 环境、Python 版本和 CANN 加载情况。请给出判断依据，不要切换到 CPU。

8T 对应 Ascend310B4，20T 对应 Ascend310B1。课堂环境使用 Python 3.9.25。需要准备新板时，教师可查阅[部署手册](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/01-deployment-and-operation.md)和[模型准备说明](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/05-models-and-npu.md)。

## 上传第一组图片 {#album-upload}

### 从传输进度看到索引进度

将这三张合成图分别保存到电脑或手机。三张图均为 640 × 480 像素，适合练习上传和搜索。也可以换成自己拍摄的、内容差异明显的照片。

[红黄几何图形](./img7/case7-warm.png) · [蓝绿几何图形](./img7/case7-cool.png) · [黑白条纹](./img7/case7-mono.png)

以下截图取自两块开发板运行的相册。图中只使用上面的三张练习图。请直接保存原始 PNG，截图或重新压缩会改变文件内容。已有这三张图的课堂实例可以直接用它们搜索，重复上传不会新增照片。

1. 点「上传」，再点「选择照片」，一次选中三张。检查已选数量后点「上传并建立 NPU 索引」。
2. 先看「文件传输」，再看「NPU 索引」。文件传输完成时，服务器可能仍在排队计算向量。等页面显示「全部完成」后，查看实际进入图库的张数。

![上传面板中的文件传输和 NPU 索引进度](./img7/album-upload.png){#fig:album_upload width=510px .center}

*图30　上传面板中的文件传输和 NPU 索引进度*

3. 点「图库」，再点「刷新图库」，找到新增的缩略图。点一张缩略图，将它设为当前照片。
4. 上传完成后，用 ChatGPT 时再次打开 `/api/index/stats`，把新的计数发到原对话；用 DSH 时请助手重新读取统计。接着问：“与上传前相比，照片和每个模型的向量各增加了多少？”如果三张都是新图，每个模型应各增加三个向量，合计九个向量。

![图库中的三张练习图，点击缩略图可切换主屏照片](./img7/album-gallery.png){#fig:album_gallery width=510px .center}

*图31　图库中的三张练习图，点击缩略图可切换主屏照片*

再上传一张完全相同的文件，观察新增数量。系统按文件内容计算 SHA-256，改名后重复上传也会识别为同一份内容。若新增数量比预期少，先看「全部完成」后的新增、重复和跳过计数。图库中的文件名取自 SHA-256 的前 16 位，红黄图对应 `7c502d5d0bb3a8fb.png`。

对照下图，找出计算文件摘要和写入向量的位置。如果传输结束时立刻搜索，哪一步可能还在进行？

![上传入库、图像编码和语义搜索](./img7/program-flow-textbook-library.png){#fig:program_flow_library width=510px .center}

*图32　上传与搜索。上传时校验SHA-256并按文件内容去重，搜索时使用与编码模型对应的FAISS索引。*

## 用文字和图片查找照片

网页的「智能搜索」只接受文字。下面先用中英文两次搜索观察自动选择，再在开发板上读取已保存的 ResNet50 向量，完成相似图实验。

### 分别用中文和英文找图

1. 在底部点「搜索」。将「语义模型」设为「自动选择」，先保留默认筛选条件。
2. 在「搜索照片」输入“黄色和红色的几何图形”，点「开始 NPU 搜索」。查看结果上方的模型标识、返回数量和最高相关度，记下红黄图的位置。
3. 将查询改为 `yellow and red geometric artwork`，再搜一次。确认模型从 Chinese-CLIP 切换到 MobileCLIP，比较同一张图的位置。
4. 换成“黑白条纹”，观察排名有没有变化。若目标图没有排在首位，检查图像是否已入库、过滤条件是否排除了它，再尝试更明确的描述。

网页把相似度换算成百分数显示。它反映该模型对图文关系的打分。不同模型的分数尺度各异，不能用两个百分数的大小判断哪个模型更准确。

![智能搜索中的查询词、模型选择和筛选条件](./img7/album-search.png){#fig:album_search width=510px .center}

*图33　智能搜索中的查询词、模型选择和筛选条件*

再把「最小宽度」改为 700，保持查询词不变。这三张宽度为 640 像素的练习图应当全部被过滤掉。清空宽度限制后再试，区分筛选条件和模型排序的作用。

### 用一张照片查找相似图

这一步在独立开发板上完成。确认三张图都已建立索引。数据库记录的是入库后的文件名，下面按文件内容的完整 SHA-256 查找，下载时改名不会影响结果。使用 DSH 且有板端执行权限时，可以让助手直接查询。使用普通 ChatGPT 或只读插件时，请它先解释下方代码，在独立开发板的 `ascend` 环境中进入 `/home/HwHiAiUser/Documents/Ascend310/deployments/case7/8t/album-v1`（20T 将末尾的 `8t/album-v1` 换为 `20t/album-b1`，自行部署的版本使用对应板型下的 `native-v1.0.0`），运行示例，再把三张练习图的排序结果交给它分析。

> 请按下方 `samples` 中的 SHA-256 在当前相册中找到三张练习图，用红黄图的 ResNet50 向量检索另外两张图。按内积从高到低列出文件名和分数，排除查询图本身。只读已有向量，不要重新编码或修改数据库。若找不到图片或遇到重名，请先说明情况。

检查结果时，确认只有另外两张图参与排名。可以让助手展示实际使用的代码，对照下面的示例，检查它是否限定了模型、排除了查询图，并以只读方式打开 SQLite。

```bash
python - <<'PY'
import sqlite3
import numpy as np

samples = {
    "warm": "7c502d5d0bb3a8fb0d10d80427713d1281878c8fab3104bb69e22b7d1053035e",
    "cool": "24891b6b1df0e74dc5102f2e58993791ec2926a5795d8ceb4ab687d406c46eaa",
    "mono": "bdd2555988a552a3b684bf4f57ac89033aff01b123a1c18d0e7b1bd51d9cc300",
}
db = sqlite3.connect("file:data/album.sqlite3?mode=ro", uri=True)
rows = db.execute("""
    SELECT p.sha256, e.vector FROM photos p
    JOIN embeddings e ON e.photo_id = p.id
    WHERE p.available = 1 AND p.deleted_at IS NULL AND e.model_id = ?
    AND p.sha256 IN (?, ?, ?)
""", ("resnet50_feature__npu__mixed_fp16", *samples.values())).fetchall()
db.close()
vectors = {digest: np.frombuffer(blob, dtype=np.float32) for digest, blob in rows}
if set(vectors) != set(samples.values()):
    raise SystemExit("Check original PNG files and ResNet50 indexing")
target = "warm"
query = vectors[samples[target]]
scores = [(float(query @ vectors[d]), name)
          for name, d in samples.items() if name != target]
for score, name in sorted(scores, reverse=True):
    print(name, round(score, 4))
PY
```

先猜一猜，模型会把形状相同的蓝绿图排在前面吗？两块板都将蓝绿图（`cool`，0.8595）排在黑白图（`mono`，0.7187）前面。换用黑白条纹作查询时，把 `target = "warm"` 改为 `target = "mono"`，按原方式再运行一次并比较排序。这里剔除了查询图本身，避免它总以接近 1 的相似度排在首位。程序处理一张尚未入库的图片时，还需由 `search_image()` 先计算图像向量。

## 智能轮播与触摸屏显示

### 观察换图和暂停

1. 回到首页，轻触照片显示控制栏。点「下一张」，看主屏换到了哪一张，再点「上一张」检查显示历史。
2. 点「暂停轮播」，等过一次自动换图间隔，观察当前照片。点「继续轮播」恢复。图库中只剩一张可用照片时，无法凭画面不变判断轮播是否暂停。
3. 在独立实例中打开「设置」，记下「触摸屏自动换图（秒）」「远程网页刷新（秒）」和「重复抑制图片数」。用三张练习图时可将重复抑制图片数设为 2，点「保存配置」。关闭面板，记录连续四次显示的文件名，最后恢复原设置。
4. 查看首页天气卡片，再在「设置」中核对纬度、经度和「天气刷新（秒）」。比较换图与天气更新的时间。换一张照片不一定会触发一次天气请求。

![服务器设置中的换图间隔、远程网页刷新和重复抑制](./img7/album-settings.png){#fig:album_settings width=510px .center}

*图34　服务器设置中的换图间隔、远程网页刷新和重复抑制*

## 电子纸相框扩展实验

使用 PhotoPainter 或 E1002 时，先做网络配对，再按设备型号查阅唤醒和方向设置。只有 PhotoPainter 需要下文的串口排查示例。直接连接 E6 的读者可跳到 E6 图像处理。没有相框时，完成浏览器轮播后可直接进入[程序测试](#src-experiment-case7-board-evidence)。

先确认当前照片能在浏览器中显示，再接入相框。通过网络取图的 ESP32 设备与开发板直接连接的 E6 使用不同的输出方式。没有相框时，可以沿图中的两条路径比较切换照片和请求图片的区别。

![显示控制与设备按ETag请求图片](./img7/program-flow-textbook-display.png){#fig:program_flow_display width=510px .center}

*图35　显示控制与设备拉图。ETag未变化时返回`304`，发生变化时才渲染并返回新内容。*

### 在设备面板查看相框

设备面板内部再按任务拆成四个互斥视图，而不是把本机屏幕、远端终端和配对表单连续堆叠在同一长页面：

- **总览**显示登记记录、型号确认、最近拉图和启用数量，并提供进入其他视图的快捷入口；
- **本机触摸屏**只管理开发板 HDMI 显示设备的轮播、方向和文件名水印；
- **已注册设备**按 Waveshare PhotoPainter、Seeed reTerminal E1002 和待确认型号分组，集中处理远端设备状态、策略、推进、启停和删除；
- **发现与配对**只负责唤醒后的局域网发现、IP 验证和身份登记。

标签使用 `tablist`/`tabpanel` 语义，同一时间仅激活一个视图；窄屏时标签排成两列，设备数量变化只更新标签副标题，不改变操作位置。这种分区使本机触摸屏成为可单独设置的设备，也避免把“发现候选设备”和“已经注册的设备”混为一谈。

1. 在「设备」中打开「发现与配对」。按 PhotoPainter 的 BOOT 键或 E1002 的绿色 Wake/Refresh 键，等相框接入同一局域网。
2. 点「发现局域网电子相册」，选中自己的设备。若没有发现，输入相框当前的 IPv4 地址，点「读取并验证 IP」。
3. 核对型号和硬件 ID，确认无误后点「验证并注册设备」。已有登记记录时，直接到「已注册设备」查看。
4. 对照「总览」中的最近拉图信息与相框画面。登记完成后相框可能仍在休眠，待设备主动取图后再核对画面。设备取图、服务器响应和屏幕刷新是三个不同的观察点。

### ESP32 与 PhotoPainter

设备先发送显示能力，服务器返回 device ID、轮询周期和 manifest。后续以 ETag 条件请求 manifest/content；JPEG profile 按设备尺寸、方向和字节上限按需编码，E6 profile 输出固定 800x480、六色、192000-byte 帧。PhotoPainter profile 返回 bounded JPEG，由上游固件继续完成六色校准、抖动和电子纸刷新。

Case7 固定记录两种 7.3 英寸设备 profile：[Waveshare ESP32-S3-PhotoPainter 官方产品页](https://www.waveshare.com/product/displays/e-paper/epaper-1/esp32-s3-photopainter.htm) / [Wiki](https://www.waveshare.com/wiki/ESP32-S3-PhotoPainter) 为 E6 六色（黑、白、绿、蓝、红、黄）800x480；Wiki Mode 1 接受 800x480 或 480x800 图像，因此内容可标记为 `landscape` 或 `portrait`；其上游板级 profile 固定 `hardware_rotation_deg=180`。 [Seeed Studio reTerminal E1002 官方 Wiki](https://wiki.seeedstudio.com/getting_started_with_reterminal_e1002/) 为 ACeP / Spectra 6 全彩 800x480，Case7 将它固定为 `landscape`，板级补偿为 `0`。方向字段只允许 `landscape`、`portrait`，不提供用户可调的 360°、90°/270°或安装角度；服务器 JPEG `rotation` 保持 `0`，配对和 URL Rotation 同步时才把 profile 补偿写入固件的 `display_rotation_deg`。E1002 的 `portrait` 请求必须拒绝。Seeed 的资料只确认面板规格，横屏限制是本项目的设备策略；厂商资料不替代固件识别和真实面板刷新证据。

#### PhotoPainter 竖屏倒置的排查

`display_orientation` 表示逻辑内容方向，`display_rotation_deg` 表示板级物理坐标补偿。官方 v2.18.0
的 Waveshare 板级头文件将补偿定义为 180 度；若服务器把该字段错误地写成 0，竖屏画面会整体
上下倒置。Case7 不在 JPEG 上再次旋转，而是在注册和 `X-Config-Payload` 中发送固定补偿，并以
`X-Album-Hardware-Rotation` 回显。读取设备 `/api/config` 时应看到 Waveshare 的 `portrait`/`180` 或
`landscape`/`180` 组合；E1002 则为 `landscape`/`0`。这不是 NPU、EXIF 或图片内容错误，不能通过
增加 90/270 度用户选项解决。

新设备在管理 API 和低层握手 API 中都必须显式携带这两个 `profile_id` 之一，JPEG 能力固定为 `["jpeg"]`；服务不会因为 800x480、设备名称或 IP 地址相同而猜测型号。缺少 profile 的记录会被标记为待确认，仍可在管理页查看，但不能取图或推进轮播，直到操作者按实物型号完成确认。

当前 LAN 部署的设备注册和取图都是 URL-only：不生成、不显示、也不要求设备令牌。服务设置私有、重新验证缓存语义和 `Vary`，不把真实文件路径暴露给设备。禁用设备返回 `404`；访问边界依赖可信局域网和服务器端设备启停状态，而不是旧固件令牌。

### 从串口启动日志取得 PhotoPainter 的 IPv4 地址

设备网页地址由路由器 DHCP 分配，不能从设备名称、MAC 或旧的租约记录推断。实际操作时只连接当前
PhotoPainter，打开串口监视器并按一次 **BOOT** 唤醒，再按复位键观察完整启动过程：

```powershell
$idfPython = 'C:\Espressif\tools\python\v6.0.2\venv\Scripts\python.exe'
& $idfPython -m serial.tools.miniterm COM17 115200
```

日志中出现 `No WiFi credentials found - Starting AP mode` 表示设备还在临时配网 AP；连接形如
`PhotoFrame - XXXXX` 的 2.4 GHz AP 后配置家庭网络。配网成功必须同时看到 `sta ip: ...`、
`HTTP server started` 和 `Web interface available at: http://...`。保存完整串口日志，地址以本次
启动打印的 IPv4 为准：

```text
profile: waveshare_photopainter_73
serial: <SERIAL_PORT>
firmware: <FIRMWARE_VERSION>
sta ip: <ESP32_IP>
web: http://<ESP32_IP>/
```

在同一局域网电脑上用这个 IPv4 地址验证，而不是登录 `photoframe.local`：

```powershell
$photoIp = '<ESP32_IP>'
curl.exe --noproxy "*" "http://$photoIp/api/system-info"
curl.exe --noproxy "*" -I "http://$photoIp/"
```

`photoframe.local` 只是可选 mDNS 别名，Windows、VPN 或路由器不支持解析时仍属正常；它不是账号、
密码或必须的登录入口。310B 相册服务器地址使用 `<BOARD_IP>:7860`；旧租约记录不能代替当前串口日志中的
地址。每次重启、换路由器或重新配网后都要重新读取 `sta ip`。
完整的端口枚举、日志保存、DHCP 变化和故障排查步骤见仓库中的
[ESP32 电子相册设备管理](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/04-esp32-device-management.md)。

### ESP32 深度休眠后的唤醒与 310B 发现

相框已连上 Wi-Fi，开发板却找不到它，该从哪里查起？图36把自动发现和手动输入 IP 两条路径放在一起。两条路径都需要先核对设备身份，再注册并等待相框主动取图。

![电子纸相框的唤醒、发现与首次拉图](./img7/album-device-pair.png){#fig:album_device_pair width=500px .center}

*图36　电子纸相框的唤醒、发现与首次拉图*

两类终端的“联网”“可发现”和“已配对”是三个独立状态。Waveshare
PhotoPainter 从深度休眠唤醒使用 **BOOT**，Seeed reTerminal E1002 使用顶部绿色
**Wake/Refresh**；醒来后先等待 Wi-Fi、HTTP 和 mDNS 服务恢复，再在 310B 上调用
`GET /api/admin/devices/discover`。该接口只查询 `_esp32-pframe._tcp`、读取每个候选的
`/api/system-info`，并保留字面 IPv4、硬件 ID、板型和固件版本供操作者选择。它不扫描网段，
也不能唤醒设备。深度休眠时 Wi-Fi、mDNS 和 HTTP 均关闭，310B 不存在可发送的网络唤醒包。

Case7 对这两类 ESP32 终端固定采用深度休眠：注册、策略更新和设备成功拉图时都写入
`deep_sleep_enabled=true`，前端不提供关闭或“调试常亮”选项。这样可以保持电池续航和实体
唤醒键的语义一致；重新刷写固件后重新注册会再次修复该配置。设备必须先由实体按键或固件
定时器唤醒，310B 才能发现并服务下一次 URL Rotation 请求。

发现为空时，可以在 310B 操作页面的 **设置 > ESP32 唤醒与发现** 中输入该地址并点击
**读取并验证 IP**；它调用只读 `POST /api/admin/devices/probe`。也可以从串口
`sta ip:` 或路由器 DHCP 租约取得当前 IPv4，直接读取 `http://<ESP32-IP>/api/system-info`；
只有 `project_name=esp32-photoframe`、`device_id`
和正确 profile 均核对后，才提交 `POST /api/admin/devices/register`。注册返回
`202/awaiting_pull` 只代表控制面配置完成；设备随后主动请求
`http://<BOARD_IP>:7860/api/devices/<device_id>/photoframe`，才算观察到真实拉图。
两台设备可能都显示 `photoframe.local`，因此不能按主机名或列表第一项自动配对。原厂
SenseCraft/Xiaozhi 固件若没有上述 API 或 mDNS 服务，必须先完成固件适配，不能仅凭外壳和
二维码判定兼容。可执行的逐步命令、故障表和证据模板见
[ESP32 电子相册设备管理](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/04-esp32-device-management.md)。

E1002 的 MicroSD 兼容性由设备固件和硬件说明决定，不是 Case7 网络传输的前提。服务器不把 SD
卡作为照片缓存；存储卡异常与深度休眠策略是两个独立条件。

### 横竖屏图像方向

图37中，两种模式都会先校正照片自身的方向。差别在于，照片和屏幕的横竖方向不一致时，是否还要按设备方向旋转画面。

![照片方向校正与 JPEG 输出](./img7/album-display-orientation.png){#fig:album_display_orientation width=500px .center}

*图37　照片方向校正与 JPEG 输出*

照片显示先执行 EXIF Orientation 校正，再应用设备 profile 的 `orientation`（`landscape` 或 `portrait`）。默认
`orientation_mode=auto` 保持照片本身的横竖构图，只将其按 `cover` 或 `fit` 放进目标画布；这是人像
照片的安全默认值。需要让最终编码帧严格匹配显示器横竖方向时，可启用
`orientation_mode=match_display`，服务会按 profile 选择 `landscape` 或 `portrait` 目标；E1002 的
`portrait` 请求直接拒绝，不通过隐式交换宽高放行。

设备可用 `X-Display-Width` 和 `X-Display-Height` 在**其已登记 profile 允许范围内**协商当前能力：
只有 PhotoPainter 可以使用 `480x800` 竖屏，E1002 的这类请求会拒绝；不可沿用旧的方向标签。JPEG 响应中的 `X-Album-Orientation` 是实际像素方向，
`X-Album-Target-Orientation` 是目标显示方向，因此 `auto` 模式下两者可以不同。尺寸、方向模式和安装
profile 的固定硬件补偿也会进入 JPEG variant/ETag，但不旋转 JPEG 像素：Waveshare PhotoPainter 为
`hardware_rotation_deg=180`，E1002 为 `0`，并分别写入固件的 `display_rotation_deg`。触摸屏
`display.*` 与 E6 `epaper.*` 的方向设置相互独立；E6 仍是固定
`800x480`、192000-byte 线协议，天气刷新或触摸屏方向变化不会让同一 E6 图帧失效并触发额外刷新。

### E6 图像处理方法

`epaper_display.py` 在 CPU 上把照片转换成 E6 面板使用的六色帧。图38上排展示图像处理，下排展示每个像素怎样写入帧缓冲区。

![E6 六色图像的编码与打包](./img7/album-e6-frame.png){#fig:album_e6_frame width=500px .center}

*图38　E6 六色图像的编码与打包*

校正方向并居中裁剪后，一帧有 $800\times480$ 个像素。量化时按面板规定的颜色编号编码，黑、白、黄、红、蓝、绿依次为 0、1、2、3、5、6，编号 4 保留。每个像素用 4 位表示，前一个像素放在高半字节，后一个放在低半字节。例如，相邻的红色和蓝色像素合成一个字节 `0x35`。整帧需要 $800\times480/2=192000$ 字节。

用 `dry-run` 检查初始化、刷新、等待 BUSY 和休眠的命令顺序。

真实硬件模式必须显式提供 SPI 设备、gpiochip 和 DC/RST/BUSY line offset。当前驱动板型号和接线尚未确认，PNG/帧 dry-run 只能证明协议编码，不能宣称微雪实屏刷新通过。PhotoPainter 六色路径同样不能由 E6 六色帧结果替代。

## 相册程序的功能与性能测试 {#src-experiment-case7-board-evidence}

先在自己的图库中复查三个现象。上传三张新图后，每个模型的向量数是否都增加了三条？重复上传是否避免了重复入库？中英文查询是否分别选用了对应的模型？记录实际结果，再对照下面的板端实验。这里检查的是从网页操作到程序返回结果的全过程。

### 复核课堂三图实验

首次建库时，从空图库上传红黄图、蓝绿图和黑白条纹图，`available_photos` 应从 0 变为 3，`embeddings_by_model` 中三个模型各有 3 条向量。本次 20T 切换到原生模型后重新建库，8T 沿用原生模型建立的三图索引。两块板再次上传红黄图都显示新增 0、重复 1。

在 8T 与 20T 上，中文“黄色和红色的几何图形”和英文 `yellow and red geometric artwork` 都把红黄图排在首位，页面显示的最高相关度分别为 52.5% 和 28.4%。改搜“黑白条纹”，第一名换成黑白图，相关度为 56.0%。将最小宽度设为 700 后两块板都返回空列表。因为三张图的宽度都只有 640 像素，筛选后没有候选图片。

### 较早的双板空图库启动检查

本节记录 8T 与 20T 两块开发板上的服务与页面结果。完整验收结论见 [`samples/case7/docs/07-validation-and-troubleshooting.md`](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/07-validation-and-troubleshooting.md)。

**表5　8T与20T相册板的运行环境**

| 项目 | 8T | 20T |
| --- | --- | --- |
| SoC | `Ascend310B4` | `Ascend310B1` |
| CANN | 8.0.0 | 8.0.0 |
| 驱动 | 25.2.0 | 25.2.0 |
| Python | 3.9.2 | 3.9.2 |
| Health | Alarm（已知状态，不作为失败判据） | Alarm（同上） |

**表6　8T与20T相册服务验收结果**

| 项目 | 8T | 20T |
| --- | --- | --- |
| `/api/health` | `status=ready`，`backend=npu` | `status=ready`，`backend=npu` |
| PyACL | 可用 | 可用 |
| admitted models | 3 个 | 3 个 |
| `/api/index/stats` | 0 张照片，空索引 | 0 张照片，空索引 |
| 电子纸后端 | `dry-run` | `dry-run` |
| 页面截图 | 通过 | 通过 |

这次启动检查使用空图库。两块板都能加载三个模型并打开页面，电子纸采用 `dry-run`，只准备输出数据。表中 Python 3.9.2 是这次检查记录的版本，课堂操作使用前文的 `ascend` 环境（Python 3.9.25）。下面的照片入库和查询来自另一次有图片的实验。

![8T 版智能相册页面](./img7/case7-board-8t-ui.png){#fig:case7_board_8t width=500px .center}

*图39　8T 版智能相册页面*

![20T 版智能相册页面](./img7/case7-board-20t-ui.png){#fig:case7_board_20t width=500px .center}

*图40　20T 版智能相册页面*

### 较早的单图检索实验

另一次 8T 实验使用 CANN 8.0、驱动 25.2.0 和 Python 3.9.25。上传一张 640 × 480 合成图后，任务约 **11.96 秒**完成，三个模型各建立一个向量。这个时间包含上传任务的处理过程，单次搜索时延需要另行计时。

**表7　8T 单图检索的原始分数**

| 查询 | 模型 | 相似度 |
| --- | --- | ---: |
| 黄色和红色的几何图形 | Chinese-CLIP RN50 | 0.502389 |
| yellow and red geometric artwork | MobileCLIP-S0 | 0.241618 |

两次查询均返回同一张照片。单图实验验证了上传、NPU 编码和文本检索能连续完成。加入其他候选图片后，目标图排在第几位才有比较意义。本节课堂配图为新绘制的练习素材，表7保留原实验输入的记录。[8T 实验记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/07-validation-and-troubleshooting.md)

当时 20T 的合成照片测试也完成了三类 NPU 向量计算和图文搜索。仓库汇总中没有列出与表7同条件的分数和耗时。[双板环境记录](https://github.com/zhouxzh/Ascend310B/blob/main/docs/release/environment-matrix.md)

### 从搜索接口到浏览器显示 {#album-api-timing}

回看图41中 500 张图库的两次测量。输入一句话后，程序还要解析请求、选择模型、检索向量并返回结果。比较接口耗时与文本编码耗时，可以看到这两种计时覆盖的工作不同。

![500 张图库的向量查询、以图搜图与文本搜索接口耗时](./img7/album-history-service.png){#fig:album_history_service width=510px .center}

*图41　500 张图库下两次 8T 程序计时*

第一次测量中，英文和中文搜索接口的 P95 分别为 19.56 ms 和 18.42 ms，第二次分别为 20.03 ms 和 19.60 ms。接口在开发板本机访问，未计入手机联网、下载和显示照片的时间。图中的以图搜图使用 MobileCLIP，包含图像编码，与前面直接读取 ResNet50 向量的练习计时范围不同。各项单独计时，不能相加当作一次完整请求的耗时。

![课堂两板的向量检索、以图搜图和中英文接口耗时](./img7/album-class-service.png){#fig:album_class_service width=510px .center}

*图42　8T 与 20T 原生模型在三图相册中的检索与接口耗时*

图42中，已有向量的 FAISS 查找在两块板上都只需约 0.20 ms（P50）。以图搜图还要先编码查询图片，所以耗时接近图17中的 MobileCLIP 图像编码。试着用这个差别解释，为什么同样查三张照片，输入图片和输入文字的等待时间会不同。

两块板都从板内访问相册，按图17的计时方法测量返回前三项的耗时。8T 上英文和中文搜索接口的 P50 分别为 18.42 ms 和 17.68 ms，20T 上分别为 15.83 ms 和 14.42 ms。这里没有计入局域网传输和缩略图显示时间。要测用户实际等待的时间，可以从点击「开始 NPU 搜索」计到三张缩略图全部显示，并记录浏览器是否使用了缓存。

### 如何复核不同环节

- 单元测试覆盖模型输入输出格式、ACL 模拟、索引隔离、上传安全、配置 revision、显示历史、设备握手/ETag 和 E6 帧；
- 模型验证覆盖 ONNX 输入输出格式、ATC 日志、OM hash、ACL 数值和有限值；
- COCO-CN 检索覆盖 20 条中文和 20 条英文查询，Recall@3 门槛均为 80%；
- 性能使用单线程、20 次预热、100 次计时、3 轮重复，报告图像/文本编码、FAISS 和 API P50/P95；
- UI 验收覆盖 1920x1080、1280x800、1024x600 和 400x900，无横向滚动、控件重叠或文字溢出；
- E6 dry-run 覆盖 EXIF、裁剪、六色、颜色编号、固定帧缓冲区、BUSY 超时和无 GPIO 拒绝。

复现实验时，把实际 JSON 报告保存在 `samples/case7/reports/`，记录板型、运行时版本、输入数量、照片 ID、文件摘要和实际结果。分别检查模型、接口、触摸屏、设备按网址取图和 E6 模拟输出。接口能返回照片，并不能说明实体电子纸已完成刷新。

## 在新开发板上部署原生模型 {#album-native-release}

已有课堂相册的同学可以跳过本节。自己搭建相册时，先确认板上已有 `ascend` 环境、CANN 8.0.0 和相册依赖。模型包只包含推理所需的文件和相关说明，程序从 GitHub 单独取得。使用前请阅读包内的 `NOTICE.txt` 和许可文件，MobileCLIP 衍生模型仅供非商业科学研究与学术开发。

**第一步，按芯片下载。** 在板上运行 `npu-smi info`，读取芯片型号。下面的链接都固定到同一次发布，每块板只需下载对应的一个目录，约 1.03 GB。

- 看到 `310B4`，选 [8T 原生模型包](https://huggingface.co/zhouxzh/smart-album-ascend310/tree/39aca8ac556fcf4232a4d4222b97c58680239e06/8t-ascend310b4-v1.0.0)。
- 看到 `310B1`，选 [20T 原生模型包](https://huggingface.co/zhouxzh/smart-album-ascend310/tree/39aca8ac556fcf4232a4d4222b97c58680239e06/20t-ascend310b1-v1.0.0)。

用 ChatGPT 时，把所选链接和下面的要求一起发给它，检查生成的命令后在板上执行。使用有板端执行权限的 DSH 时，可以让它先核对目录，再执行下载和校验。

> 请从 Hugging Face 的 `zhouxzh/smart-album-ascend310` 下载我选中的目录，固定提交 `39aca8ac556fcf4232a4d4222b97c58680239e06`（标签 `case7-native-v1.0.0`）。优先用 `https://hf-mirror.com`。把目录内容放在 `/home/HwHiAiUser/Documents/Ascend310/assets/case7/<板型>/native-v1.0.0/`，板型填 `8t` 或 `20t`。保留子目录结构。若目标目录已存在，先停下核对，不能覆盖。

**第二步，校验文件。** 进入刚才的目录，应能同时看到 `SHA256SUMS`、`manifest.json` 和 `models/`。先用[固定版本的总清单](https://huggingface.co/zhouxzh/smart-album-ascend310/raw/39aca8ac556fcf4232a4d4222b97c58680239e06/SHA256SUMS)核对所选包的清单摘要，再检查包内文件。

```bash
sha256sum SHA256SUMS
sha256sum -c SHA256SUMS
```

第一行输出的 64 位摘要要与总清单中对应板型的那一行完全相同。第二条命令应显示 21 项 `OK`。若出现 `FAILED` 或文件缺失，重新下载对应文件并复核。不要只取五个 OM，程序还会核对五个 ONNX、两个分词文件和模型登记表。

**第三步，部署并试搜。** 从 [GitHub 固定提交](https://github.com/zhouxzh/Ascend310B/tree/9b7f87594a0bbbc9cd996572abbfe99a1052a860/samples/case7)取得程序。继续让助手按下面的要求操作。完整命令见[部署手册](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/01-deployment-and-operation.md)。

> 请按以下信息取得相册程序。
>
> - 仓库为 `https://github.com/zhouxzh/Ascend310B`。
> - 固定提交为 `9b7f87594a0bbbc9cd996572abbfe99a1052a860`。
> - 只提取 `samples/case7`。
>
> 项目根目录为 `/home/HwHiAiUser/Documents/Ascend310/`。把程序部署到该目录下的 `deployments/case7/<板型>/native-v1.0.0/`。保留程序自带的模型目录，在新版本中用 `models` 链接到已校验的整套 `models/`。
>
> 将 `SMART_ALBUM_PHOTO_DIR` 设为项目根目录下的 `workspaces/case7/<板型>/hf-v1.0.0/library`。启用 `ascend` 和 CANN，禁用用户目录的 Python 包，核对登记表和三个模型。
>
> 不要停止已有服务或复用旧索引。仅在 7860 端口空闲时，从新版本目录运行 `python app.py --host 0.0.0.0 --port 7860 --backend npu --touchscreen`，返回访问网址。

打开[服务和模型检查](#album-check)，确认后端是 `npu`。按[上传第一组图片](#album-upload)建立新索引，三个模型应各有 3 条向量。搜索“黑白条纹”，确认黑白图排在第一位。固定提交的上传提示与课堂截图略有差别，重复上传时可直接比较 `/api/index/stats` 中的计数。

## 常见问题与排查

- **页面打不开**。在板端检查健康接口。若本机可访问，核对电脑使用的开发板 IP、网络和端口。若服务退出，查看 `logs/smart_album.log`。
- **能上传却搜不到**。检查「NPU 索引」是否完成，再核对三个模型的向量数、查询语言和筛选条件。
- **同一张图重复出现或切换慢**。检查可用照片数量、轮播设置和原图尺寸。缩放大图和编码 JPEG 也会占用时间。
- **相框配置成功但画面未变**。先看设备是否真的拉过图，再看照片是否变化和相框是否休眠。[更多排查步骤](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/08-troubleshooting.md)

## 实验练习与拓展

尝试在图库中加入几张颜色相近、物体不同的照片。固定使用一种模型，分别按颜色和物体搜索，记录目标图的排名。挑出一个排序不理想的例子，说明改变查询词后排名怎样变化。

再选一条没有排在首位的查询，记录目标照片是否进入前三名。保持模型和图库不变，只改一个筛选条件，解释目标照片是被过滤掉了，还是仍在候选中但排名靠后。

### 让助手改进一次搜索体验

如果最小宽度设为 700，三张练习图都会被过滤掉。试着让助手在本地开发副本中改进这个提示。

用 ChatGPT 普通对话时，提供 `samples/case7/web/app.js` 中处理 `#search-form` 提交的代码，请它给出修改前后的差异和验证步骤，在本地副本中应用并测试。用 DSH 或已获本地工作区权限的 ChatGPT 编程助手时，可直接指定该文件并提出以下要求。

> 请先找到搜索结果为空时的提示代码。仅在启用了筛选条件且没有结果时，提示用户检查尺寸、格式和人物筛选。保持模型、排序和接口不变。先展示修改差异，再在本地验证有筛选、无筛选和正常返回结果三种情况，不要部署到课堂服务器。

对比修改前后的页面，检查提示是否说明下一步能做什么。没有搜索结果时，页面无法仅凭空列表断定是哪个条件造成的，提示应避免直接下结论。

实验结束后，若本次由助手启动了独立实例，可告诉它：“只停止本次由你启动的智能相册，核对进程和端口，并保留照片、索引与配置。”原先就在运行的服务保持原状。

## 使用限制与许可证

- MobileCLIP 使用 Apple Machine Learning Research Model License，按清单中的非商业研究/教育边界使用；Chinese-CLIP 代码和权重许可应以固定上游仓库为准；ResNet50 使用 torchvision/ImageNet 研究教育资产。
- COCO-CN 是唯一公开测试集；图像来源于 COCO-CN/MS-COCO，使用时必须保留 manifest 的来源和许可证字段。
- Open-Meteo 是默认天气服务，网络失败时只能使用最后有效状态。
- PhotoPainter 使用上游 `v2.18.0` 固件；Case7 不维护自定义 ESP32 固件分支。
- 服务无管理员登录，只适合可信局域网，禁止公网暴露。
- 微雪 E6 驱动板型号和 GPIO/SPI 接线尚未确认，真实实屏刷新是独立后续验收。
- 通用 ESP-IDF 客户端需要具体 ESP32 变体、显示控制器、总线、GPIO、电源、Flash/PSRAM 和 IDF 版本后才能安全实现；当前先使用 HTTP 协议和上游 PhotoFrame[^6]。

## 小结

上传一张照片时，三个图像编码器分别为它建立向量。搜索时，查询内容决定使用哪个模型，筛选条件缩小候选范围，相似度决定排列顺序。遇到“搜不到”时，先看索引进度，再看模型和筛选条件，最后才考虑如何改写查询词。判断体验是否改善，可以同时观察目标照片的排名和等待时间。

## 参考资料 {#src-experiment-case7-references}

- [Apple MobileCLIP](https://github.com/apple/ml-mobileclip)
- [OFA-Sys Chinese-CLIP](https://github.com/OFA-Sys/Chinese-CLIP)
- [COCO-CN 论文](https://arxiv.org/abs/1805.08661)
- [Waveshare E6 Python 驱动](https://github.com/waveshareteam/e-Paper/blob/master/RaspberryPi_JetsonNano/python/lib/waveshare_epd/epd7in3e.py)
- [Ascend samples](https://github.com/Ascend/samples)
- [ESP32 PhotoFrame](https://github.com/aitjcize/esp32-photoframe)
- [Andy：基于 CLIP 模型特征搭建简易的个人图像搜索引擎](https://andy9999678.me/blog/archives/239)
- [atarss/clip-image-search](https://github.com/atarss/clip-image-search)

[^1]: Apple. *ml-mobileclip*. https://github.com/apple/ml-mobileclip
[^2]: OFA-Sys. *Chinese-CLIP*. https://github.com/OFA-Sys/Chinese-CLIP
[^3]: Yuan, Y. et al. *Building a Large Scale Multimedia Dataset with Chinese Captions*. https://arxiv.org/abs/1805.08661
[^4]: Waveshare Team. *e-Paper*. https://github.com/waveshareteam/e-Paper
[^5]: Ascend. *samples*. https://github.com/Ascend/samples
[^6]: aitjcize. *esp32-photoframe*. https://github.com/aitjcize/esp32-photoframe
[^7]: Andy. *基于 CLIP 模型特征搭建简易的个人图像搜索引擎*. https://andy9999678.me/blog/archives/239
[^8]: atarss. *clip-image-search*. https://github.com/atarss/clip-image-search
