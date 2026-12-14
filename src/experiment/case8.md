# 案例 8：实时手势识别

## 用手势控制一次翻页 {#项目简介}

站在讲台前，举起手掌让课件暂停，握拳后翻到下一页。怎样让程序分清讲课时随意挥手和有意发出的指令？第一步是找出画面中每只手的位置，判断它做了什么手势。第二步才是决定是否执行动作。本例完成第一步，在电脑浏览器里显示手势框、类别和分数。把连续几帧的结果变成一次翻页指令，留作章末练习。

图1中，整图分类只给整张照片一个判断。如果两个人同时做出不同手势，分类结果无法说明谁举了哪只手。手部定位可以给出两个框，手势检测还要为每个框分别判断类别。本例逐帧处理静态手势，挥动方向需要在多帧之间继续跟踪。

![整图分类、手部定位与手势检测的输出](img8/gesture-task.png){#fig:case8-task width=485px .center}

*图1　同一帧图像对应的三种视觉任务*

摄像头每秒采集30帧，两帧相隔约33毫秒。若推理一次需要更长时间，把每一帧都排队处理会让画面越来越滞后。昇腾310B在本地用神经网络处理器（NPU）运行检测模型，程序把带框画面编码成H.264视频，经WebRTC送到浏览器。稍后会看到，视频流畅和识别结果更新快需要分别观察。

### 实验器材

- **一块开发板和配套电源**。8T（Ascend310B4）或20T（Ascend310B1）任选其一。比较两块板时再准备第二套。
- **一只USB摄像头**。接到开发板上，建议支持MJPG格式的640×480、30帧/秒。做高清实验前再确认是否支持1280×720。两块板可以轮流使用同一只摄像头。
- **一台电脑和局域网连接**。电脑上准备SSH客户端和支持WebRTC、H.264的浏览器。电脑和开发板接入能互相通信的网络，使用有线网络时准备网线。
- **可选的支架和素色背景板**。固定拍摄距离，背景板挡住无关区域。课堂演示时只让手进入画面，不拍摄旁人。没有摄像头也能先做模型计时和单图检测。

### 学习目标

学完本章，你应能画出三尺度特征的流向，解释一个检测框怎样回到原图，读懂模型耗时和视频帧率，独立完成一次浏览器手势检测，并定位画面不出现或有画面却没有检测框的原因。进阶实验下载并校验ONNX，在目标板上转换为昇腾离线模型（OM），再用Python接口PyACL验证模型输入和输出。

## 模型与数据集

[HaGRID](https://github.com/hukenovs/hagrid)为手势图像提供边框和类别标注。训练时，模型通过大量标注学习手形和位置。实际运行时只提供图像，无须在开发板上训练。观察同一只手从握拳到竖起拇指的过程，框可能仍在原处，标签却应从 `fist` 变为 `like`。手指被遮挡时，类别也可能改变。

### 四份权重怎样选择

文件名中的 `n` 和 `x` 表示不同规模的网络。先用 `YOLOv10n_gestures.om` 做课堂实验，再换成较大的模型观察变化。对照本次四份ONNX的分类层和配套标签文件，有一个容易忽略的差别。

- `YOLOv10n_gestures` 和 `YOLOv10x_gestures` 都有34个类别，包含 `no_gesture`。同一幅图可用来检查两种规模的模型是否给出相同标签。
- `YOLOv10n_hands` 的分类层也有34个输出，标签顺序与前两份相同，模型权重不同。
- `YOLOv10x_hands` 有48个类别，包含 `left_hand_heart` 和 `right_hand_heart` 等细分类别。索引3在34类表中是 `point`，在48类表中却是 `right_holy`。若框的位置合理、名称却系统性地错位，先核对同名标签文件。

[HaGRID的模型列表](https://github.com/hukenovs/hagrid#models)把手势检测和手部定位分开列出。想知道“手在哪里”，用 `hands` 观察框的位置和数量。想知道“做了什么动作”，选 `gestures`。导出文件保留了多少项标签，不能说明模型学会了多少种手势。

### YOLOv10n的三尺度检测结构 {#case8-yolov10n-architecture}

沿图2从上往下读。主干网络逐级缩小特征图。中间的特征融合网络让不同尺度交换信息。检测头在每个位置预测框和类别。图中按通道数、高度、宽度标记特征张量，省略了批次维度。

![YOLOv10n手势模型的主干、FPN与PAN融合以及一对一检测头](img8/case8-yolov10n-gestures-textbook.png){#fig:case8-yolov10n-gestures width=485px .center}

*图2　HaGRID YOLOv10n手势模型的推理结构*

### 主干网络怎样保留手指细节

浅层卷积对边缘、指缝和轮廓敏感。越往深处，一个特征点能汇集越大范围的信息，有助于判断整只手的形状。图3中，输入边长640，P3、P4、P5相对输入的步幅依次为8、16、32。若远处一只手在输入图中宽40像素，映射到三个尺度上分别约占5格、2.5格、1.25格。只用最后一层，很难保留指尖之间的间隙。

```{=latex}
\Needspace{.47\textheight}
```

![主干网络的三个特征尺度](img8/gesture-backbone.png){#fig:case8-backbone width=485px .center}

*图3　YOLOv10n主干网络各阶段的空间尺寸*

C2f模块先用1×1卷积调整通道，再将特征分成两部分。一部分直接保留，另一部分经过连续的瓶颈块。图4用两个瓶颈块示范，拼接时保留两个初始分支和各块的输出，最后用1×1卷积混合这些信息。这样，短路径的局部细节和较深层的组合特征可以同时传给下一层。

![C2f的通道拆分、瓶颈块与拼接](img8/gesture-c2f.png){#fig:case8-c2f width=485px .center}

*图4　含两个瓶颈块的C2f模块*

图5中的SCDown将通道变换和空间下采样分开。第一步在每个像素位置混合通道，第二步对每个通道单独做步幅为2的卷积。空间尺寸减半时，通道数可以增加。到主干末端，快速空间金字塔池化（SPPF）串联池化操作，汇集不同范围的特征。部分自注意力模块（PSA）只让部分通道计算不同位置之间的联系，再与其余通道融合。

```{=latex}
\Needspace{.38\textheight}
```

![SCDown的逐点卷积与逐通道下采样](img8/gesture-scdown.png){#fig:case8-scdown width=485px .center}

*图5　从P3到P4的下采样*

### 特征融合怎样兼顾远近两只手

图6上半部分是特征金字塔网络（FPN）的自上而下路径。先把20×20的深层特征上采样到40×40，与主干相同尺寸的特征按通道拼接，再融合到80×80。细网格由此获得整只手的上下文。路径聚合网络（PAN）再从80×80逐级下采样，让较粗的网格也能利用边缘定位信息。

![主干特征与双向特征融合](img8/gesture-neck.png){#fig:case8-neck width=485px .center}

*图6　FPN与PAN的双向融合，绿色节点送入检测头*

本例n模型送入检测头的三张特征图分别为 `64×80×80`、`128×40×40` 和 `256×20×20`。x模型相应的通道数变成320、640和640，空间尺寸不变。x模型加深了部分模块，还在更多阶段使用带紧凑倒置块的C2fCIB。块内用逐通道卷积提取空间信息，用逐点卷积调整通道。可以对照[网络配置n](https://github.com/THU-MIG/yolov10/blob/main/ultralytics/cfg/models/v10/yolov10n.yaml)和[网络配置x](https://github.com/THU-MIG/yolov10/blob/main/ultralytics/cfg/models/v10/yolov10x.yaml)查看各层连接。

### 为什么训练时有两个检测分支

一只手附近的多个位置都可能提出合理的框。训练时，一对多分支让多个位置获得监督信号。一对一分支为每个目标选择一个匹配位置，学习减少重复预测。[YOLOv10论文](https://arxiv.org/abs/2405.14458)中的一致双重分配让两条分支采用一致的匹配偏好。图7中只有一对一分支进入本例导出的推理图。

![一对多与一对一分支的训练和导出](img8/gesture-dual.png){#fig:case8-dual width=485px .center}

*图7　训练分支与导出的推理分支*

### 一个检测框怎样生成

三个尺度一共有6400＋1600＋400＝8400个位置。对每个位置，回归分支分别预测到左、上、右、下四条边的距离分布。对每一边的16个离散值做归一化并求加权平均，结合网格中心和步幅换算成框的两个角。分类分支计算各类别的分数。图8中的Top-K按分数筛选候选结果。

```{=latex}
\Needspace{.44\textheight}
```

![三个尺度的分类和边框回归](img8/gesture-head.png){#fig:case8-head width=485px .center}

*图8　三尺度检测头的解码与候选筛选*

`output0` 的形状为 `[1,300,6]`。一张图保留300行候选，每行依次为左上角坐标、右下角坐标、分数和类别索引。300是输出容量，实际目标数还取决于分数阈值。一行的最后两项若为0.86和14，查34类标签表，从0开始数，索引14是 `fist`。分数0.86只描述当前预测，不能据此说模型准确率为86%。

### 把检测框画回原图

图9左列从上往下演示等比缩放与补边（Letterbox），右列从上往下还原同一个角点。1280×720的画面等比缩到640×360后，上下各补140行。模型中的点(160, 230)去掉上边填充得到(160, 90)，再除以0.5回到(320, 180)。对两个角都做同样的逆变换，并把越界坐标限制在原图内。实际程序使用每帧记录的缩放系数和补边量。

![原图到模型输入和坐标逆变换](img8/gesture-letterbox.png){#fig:case8-box width=485px .center}

*图9　宽屏图像的补边与坐标恢复*

**试算一下。** 若直接把模型坐标乘2，框会沿哪个方向偏移？在这个例子中，漏掉的140行补边会使框向下偏280像素。

## 神经网络的实测结果

先用六张公开图片检查模型转换，再用[HaGRIDv2 的固定测试子集](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/ff8d98f3a7ae09218aa086e0526a7a069b9189e6/case8)评估精度，最后换成石头剪刀布图片。三次实验分别回答三个问题：转换后结果变了吗？模型能认出多少手势？换个拍摄场景还能认出来吗？需要复现实测时，按[测试数据下载步骤](#case8-data)选择对应子集。

### 重叠的两个框为何少了一个

模型的一对一分支已经能直接给出候选框。当前样例还会在CPU上调用一次OpenCV的非极大值抑制（NMS）。这个步骤先留下分数高的框，再按交并比（IoU）去掉与它过度重叠的框。交并比等于两框相交的面积除以合并后的面积。分数阈值Conf决定哪个候选能参加比较，IoU阈值决定何时抑制。

图10给出两个100×100的框，第二个相对第一个向右、向下各移动10像素。两者交集为8100，并集为11900，IoU约0.68。分数为0.90和0.80，都超过0.25。现在把IoU阈值设为0.45，预测会剩几个框？

![两个不同类别重叠框的抑制结果](img8/gesture-nms.png){#fig:case8-nms width=485px .center}

*图10　统一抑制和按类别抑制的保留规则*

在8T和20T上向原有后处理函数送入这对构造框，结果相同。两个框同类时，两种方法都留下1个。只改第二个框的类别，当前程序仍留下1个，按类别分别处理则留下2个。如果画面中确有两只不同手势的手，统一抑制可能漏掉一只。若同一只手同时得到两个不同的类别，按类处理又可能多留一个框。要决定怎样改程序，还需要核对有标注的遮挡样本。

### 同一张图转换前后会得到什么结果

选用[MediaPipe公开测试样本](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/testdata/vision/BUILD)中的握拳、点赞、食指向上、胜利手势和两张手掌图。每张图只预处理一次，分别交给ONNX Runtime参考模型和本板原生OM。先比较最高分候选的类别，再看分数变化。以8T的轻量手势模型为例，握拳图的最高分标签都是 `fist`，分数从0.9441变为0.9434。两者都高于默认阈值，微小差异没有改变这次判断。

图11中每根柱表示六张图上最高分变化的平均幅度。先对每张图的两个分数相减，取绝对值，再对六个差值求平均。例如从0.94变成0.93，相差1个百分点。

![两种芯片上四个模型与ONNX的最高分偏差](img8/gesture-delta.png){#fig:case8-delta width=535px .center}

*图11　相同输入下原生OM与ONNX的最高分差异*

两块板上，每个模型的六张图最高分标签都与各自的ONNX一致。两款 `gestures` 依次给出 `fist`、`like`、`one`、`peace`、`palm`、`palm`。两款 `hands` 的最高分索引始终是0，网页按标签表显示 `grabbing`。即使对着镜头点赞也看到这个词，先检查选的是哪一类模型。这里的6次一致只能说明转换前后这几次预测相符。要评估检测精度，还需逐框比对人工标注。

再看六张图通过0.25分数阈值后的框数。两块板上的 `x_hands` 各有7个框，另外三个模型各有6个。统一抑制和按类别抑制都没有改变这组数量。图10中的构造框能稳定展示两种规则的区别，单靠这六张图看不出来。

```{=latex}
\Needspace{.93\textheight}
```

### 同一只手为什么会留下两个标签 {#case8-hagrid}

从[HaGRIDv2官方测试集](https://github.com/hukenovs/hagrid/tree/1f2ff7b2a6e648ad50328e565428bb1130cced01)按图片编号的哈希顺序每类取10张，共34类。8T和20T各跑四个原生OM，结果只代表这340张图。

8T轻量手势模型遇到一张标为 `ok` 的图，同一位置有两个预测，`grabbing` 得分0.303，`ok` 得分0.287。两个框与标注框的IoU都约为0.76，分数也都超过0.25。怎样决定保留哪个？

- **免NMS** 直接保留通过分数筛选的结果。这只手留下两个标签。
- **统一NMS** 将所有类别放在一起比较，保留得分更高的 `grabbing`，正确的 `ok` 被抑制。网页默认采用这种方式。 网页只能调节阈值，三种处理方式的对照在离线评测中完成。
- **按类别NMS** 只在同类内部比较。两个标签都能留下，但同一只手要触发哪个动作，还需程序进一步判断。

图12中，n和x分别代表轻量和大型模型。三种方法共用一次推理输出，NMS阈值为0.45。计分要求同类、IoU至少0.50，每个标注只匹配一次。

![双板手势模型在三种后处理下的精度对照](img8/gesture-hagrid-gestures.png){#fig:case8-hg-gestures width=530px .center}

*图12　HaGRIDv2测试子集上的手势检测精度（340张）*

两板独立计分，结果一致。轻量模型用统一NMS时，精确率（Precision）为406÷413，约98.31%，召回率（Recall）为406÷408，约99.51%。按类别NMS多找回1个，误检也从7个增到8个。

```{=latex}
\Needspace{.89\textheight}
```

### 双手比心应该算几个框 {#case8-hagrid-hands}

如果要识别“双手比心”这个动作，标注用一个大框圈住两只手。如果要找到每只手的位置，标注会给左右手各一个框。按照[官方标注转换规则](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/converters/hagrid_to_yolo.py)，同一批图片共有408个手势标注框、478个单手标注框。手势标注还包括画面中未做指定动作的手，因此 `no_gesture` 有78个框。

![双板手部定位模型在三种后处理下的精度对照](img8/gesture-hagrid-hands.png){#fig:case8-hg-hands width=530px .center}

*图13　HaGRIDv2测试子集上的手部定位精度（340张）*

图13中，手部定位只分一个类别，统一NMS和按类别NMS的结果自然相同。以 `x_hands` 为例，三种方式都找到了478只手。加上NMS，误检从13个降到7个。在这组图片上，NMS减少了误检，同时保留了已找到的手。

再看两图的后两列。计算平均精度（AP）时，先把候选分数下限降到0.001，再按置信度从高到低纳入预测，在101个召回点上取插值精确率的平均值。对各类别的AP求平均得到mAP。mAP50要求IoU至少为0.50，mAP50–95将匹配标准从0.50逐次提高到0.95，步长0.05，再对十组结果求平均。定位框稍有偏移，就可能通过较宽松的标准，却通不过严格的标准。

轻量手势模型只漏掉一两个框，单个样本就能影响排序。选型还应结合推理耗时，并在实际场景中复测。

```{=latex}
\Needspace{.78\textheight}
```

### 跨数据集泛化实验中的检测框和置信度 {#case8-predictions}

把相同的模型用到石头、剪刀、布游戏中，保持网页默认的统一NMS和分数阈值。图14中有五只手。先看蓝色实线框上的手势名称和置信度，再与橙色虚线标注框比较。只要模型画出了框，就算认对了吗？

![张掌、剪刀和握拳的人工标注与模型预测](img8/gesture-predictions.jpg){#fig:case8-predictions width=535px .center}

*图14　8T上YOLOv10n_gestures的预测框与人工标注框*

- **左图**的 `palm` 表示张掌，置信度为0.536。标注框包含一段前臂，预测框主要圈住手掌和手指。两框的IoU约为0.459，按0.50的标准，这次预测没有匹配成功。
- **右上图**中左边的手被识别为 `peace`，置信度为0.867。右边的手虽然也有框，标签却是 `no_gesture`，没有认出“布”。
- **右下图**中两只手都握拳。模型只把左边的手判为 `fist`，置信度为0.902。按手势计分，这张图认对一个，漏掉一个。

图片和标注来自rock-paper-scissors-2的[Rock Paper Scissors](https://universe.roboflow.com/rock-paper-scissors-2/rock-paper-scissors-bwev7)，按[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)授权。图14使用[Xuban整理版](https://huggingface.co/datasets/Xuban/rock-paper-scissors-roboflow/tree/425d28ee29ed2f13b0427b12bd70f49debb7fc45/images/val)的第46、84、90张验证图，叠加标注框、板端预测和分数后组合排版。

```{=latex}
\Needspace{.77\textheight}
```

### 为什么换成石头剪刀布后召回率只有7.50% {#case8-accuracy}

两块板各用四个原生OM跑完同一组100张验证图，共有160个标注框，其中石头58个、布56个、剪刀46个。图15上半部分考查手势，位置和类别都要正确。下半部分只考查手的位置，把三种手势都算作“手”。比较模型时应在同一任务内看。

本次把 `fist` 归为石头，把 `palm`、`stop` 和 `stop_inverted` 归为布，把 `peace` 和 `peace_inverted` 归为剪刀。先用网页默认的置信度阈值0.25和NMS阈值0.45筛选，再按IoU不低于0.50逐一匹配。每个标注框只能匹配一次。以轻量手势模型为例，99个预测框中有40个标为 `no_gesture`，另有45个属于三种手势之外的类别。这85个框不参加三类预测的计数，未匹配的标注仍算漏检。

- **精确率（Precision）**回答“报出来的石头、布、剪刀有多少是对的”。14个三类预测中有12个匹配成功，精确率为12÷14，约85.71%。
- **召回率（Recall）**回答“应该认出的手势找回了多少”。160个标注中只匹配了12个，召回率为12÷160，即7.50%。

![四个模型在两块开发板上的精确率、召回率与平均精度均值](img8/gesture-accuracy.png){#fig:case8-accuracy width=535px .center}

*图15　石头、布、剪刀验证集上的检测指标。手势精确率只统计映射到这三类的预测框。*

两块板独立计分，汇总值相同。换用 `x_gestures`，匹配数从12个增加到13个。`x_hands` 定位到113只手，却不能据此判断手势。轻量手势模型在HaGRIDv2子集上能找回99.51%的标注，换到游戏图片后只找回7.50%。两次实验的动作定义、方向和标注范围都变了。

用8T轻量手势模型做两次对照。只改成按类别NMS，匹配数从12个变为13个。只把100张图顺时针旋转90°，推理后还原框坐标，匹配数增至33个。排查这组游戏图片的漏检时，值得先检查手势方向和标签含义。

### 一次推理需要多久 {#case8-latency}

两块板在各自芯片上用CANN 8.0.0的ATC编译，使用相同的四份ONNX。给PyACL传入形状为 `[1,3,640,640]` 的全零FP32张量，每个模型预热5次，连续测3组，每组20次。只计从调用 `infer` 到拿到输出的时间，包含调用内的数据搬运，不包括相机、预处理、画框、编码与网络。

图16的P50是60次耗时的中位数。图17的P95反映较慢的调用，约95%的调用在这个时间内完成。

![四个模型在两块板上的推理耗时中位数](img8/gesture-p50.png){#fig:case8-p50 width=465px .center}

*图16　原生OM单次推理耗时的中位数*

![四个模型在两块板上的推理耗时第95百分位数](img8/gesture-p95.png){#fig:case8-p95 width=465px .center}

*图17　原生OM单次推理耗时的第95百分位数*

图16中，8T上轻量手势模型的P50为28.38毫秒，换成大型手势模型后为220.97毫秒。在20T上，这两个数分别为24.05和166.86毫秒。

把轻量手势模型的P95和30帧/秒对应的33.3毫秒间隔比较，还剩多少时间可以用来处理图像？若推理本身就超过一帧的间隔，可以让显示线程继续播放新画面，推理线程只处理最近的一帧。

这组计时适合选出要在相机上试用的模型。视频每秒能更新多少次检测结果，还要在运行页面上观察「推理」。

```{=latex}
\Needspace{.60\textheight}
```

## 系统流程

图18从上往下展示一帧图像的处理过程。绘图后按网页所选的编码器走其中一条路径。从USB摄像头读到的原图保留给绘图线程。供模型使用的副本先等比缩放、补边，再将蓝绿红通道（BGR）调换为红绿蓝（RGB），像素值除以255，最后按批次、通道、高、宽（NCHW）排列成 `1×3×640×640` 的张量。摄像头分辨率可以改变，网页无法改变已编译模型的输入尺寸。

![从USB摄像头、OM推理和结果绘制到H.264编码与WebRTC播放](img8/case8-webrtc-flow-textbook.png){#fig:case8-webrtc-flow width=485px .center}

*图18　实时手势识别与WebRTC推流。两种H.264编码方式共用同一条NPU推理路径。*

在 `samples/case8` 中，`hagrid_yolo` 负责预处理、调用PyACL、恢复坐标和绘制检测框，`scripts` 提供模型转换、OM推理和WebRTC服务入口。网页来自 `web`，相机、数字视觉预处理（DVPP）和硬件视频编码（VENC）的适配代码在 `webrtc_app` 中。打开网页后，浏览器从 `/health` 读取默认设置，从 `/models` 获取模型列表。点击「开始」才经 `/offer` 交换会话描述（SDP），协商视频连接。运行时可从 `/stats` 查看采集、推理和编码状态。

### 采集、推理和编码为什么可以不同步

采集线程不断读帧，推理线程选取新帧送入NPU，绘图线程用最近的检测结果标注画面。手移动得快时，框可能短暂留在原位置。此时即使画面每秒更新30次，检测框也可能只更新十几次。比较网页上的「采集」和「推理」，可以判断瓶颈在哪一步。

MJPG将每一帧独立压缩为JPEG，YUYV传输未压缩的像素数据。OpenCV负责常用的采集和解码。选择「DVPP JPEGD」时，应先确认相机能提供MJPG。视频硬件编码器需要NV12格式，亮度单独存放，色度交错存放。程序把绘制后的画面转换成编码器需要的像素格式，再压缩成H.264送给浏览器。

- **CANN VENC** 使用硬件编码。创建通道或编码失败时，程序报告错误并停止推流。
- **CPU libx264** 由使用者主动选择，用CPU完成视频编码。手势检测依旧运行在NPU上。程序不会在VENC出错后自行切换。

## 用ChatGPT或DSH准备实验

已经配好开发板的同学，先向老师确认板型和发行目录。若服务也已经启动，直接从“WebRTC推流”一节开始，不要重复启动服务。空白开发板先看[独立部署与模型转换](#case8-convert)，再回到这里。

### 两种工具共用一个任务

> 请帮我在选定的昇腾310B上运行实时手势识别。先只读核对芯片、ascend环境、CANN、模型与标签、USB采集节点和已有服务。先选YOLOv10n_gestures，给出实际目录、可用视频格式和浏览器地址。经我确认后再做20次模型计时和60帧无窗口采集。只返回数值和错误，不保存或上传相机图像，不修改系统权限，不停止其他进程，不自动更换编码器。遇到异常时指出最先失败的一步。

**使用ChatGPT。** 将上面的任务和板型一起发给助手。普通对话中，在自己的SSH终端执行核对后的命令，只粘贴去掉地址和个人信息的文本结果。使用昇腾调试插件时先核对目标板和只读检查范围，运行前检查预览，执行后核对实际输出。

**使用DSH。** 在项目工作区选择对应的8T或20T目标，核对SSH用户和执行权限。让DSH先列出选中的芯片、模型目录和设备节点，再确认本次允许的短时测试。没有板端执行权限时，按下面的步骤在SSH终端操作。两种方式都要从实际输出读出模型形状、处理帧数和推理次数。

```{=latex}
\Needspace{.32\textheight}
```

### 确认模型和环境 {#case8-env}

在板端进入老师提供的发行目录。以下目录与本章离线实验一致，20T把路径中的 `8t` 换成 `20t`。其他发行版本以实际目录为准。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd /home/HwHiAiUser/Documents/Ascend310/deployments/case8/8t/4eb2012-lab1
python -c "import sys,acl,cv2,aiortc,av; print(sys.executable,sys.version,acl.__file__); print(aiortc.__version__,av.__version__)"
npu-smi info
ls -lh models/YOLOv10n_gestures*
```

Python应来自 `ascend` 环境，课程使用Python 3.9.25。8T对应310B4，20T对应310B1。确认同一文件名前缀下有 `.om`、`_labels.txt` 和 `_metadata.json`。只有ONNX时还需要转换。若无法导入 `acl`，先确认在**同一个终端**激活了环境并加载了CANN。

## OM推理 {#om-推理}

先不打开摄像头。下面这项测试用全零输入预热5次，再计时20次。

```bash
python scripts/infer_om_camera.py \
  --benchmark-runs 20 --warmup-runs 5 --print-model-info
```

找到 `input[0]`、`output[0]` 和 `benchmark runs=20`。输入应为 `(1, 3, 640, 640)`，输出应为 `(1, 300, 6)`，随后能读到平均、最短和最长耗时。若加载失败，先查OM的目标芯片和CANN版本，此时与摄像头无关。

再用一张公开的[握拳测试图](https://storage.googleapis.com/mediapipe-assets/fist.jpg)检查检测框。以下命令在发行目录执行，已有图片会直接校验。看到 `inputs/fist.jpg: OK` 后再运行推理。若校验失败，先移走有问题的文件再重新下载。

```bash
mkdir -p inputs
if [ ! -e inputs/fist.jpg ]; then
  curl -fsSL --max-time 60 https://storage.googleapis.com/mediapipe-assets/fist.jpg -o inputs/fist.jpg.part &&
  echo '43fa1cabf3f90d574accc9a56986e2ee48638ce59fc65af1846487f73bb2ef24  inputs/fist.jpg.part' | sha256sum -c - &&
  mv -n inputs/fist.jpg.part inputs/fist.jpg
fi
echo '43fa1cabf3f90d574accc9a56986e2ee48638ce59fc65af1846487f73bb2ef24  inputs/fist.jpg' | sha256sum -c - &&
python scripts/infer_om_camera.py --source inputs/fist.jpg --once --no-window
```

在本章两块板上，默认手势模型的结果中可读到 `class_id` 为14，置信度约为94.34%，按标签表查到 `fist`。换用自己的图片时，先检查框是否落在手上，再核对类别。没有摄像头时可跳过USB采集，直接做下面的[彩条回放](#case8-bars)。

```{=latex}
\Needspace{.25\textheight}
```

### 摄像头权限

将摄像头接到开发板，确认没有其他程序占用。先检查节点的名称和采集能力。下面以 `/dev/video0` 为例。

```bash
v4l2-ctl --list-devices
id
ls -l /dev/video*
v4l2-ctl -d /dev/video0 --list-formats-ext
fuser /dev/video0
```

找到USB摄像头名称，选择能列出视频格式和尺寸的采集节点。相邻的节点可能只提供元数据，`vin-media` 也可能属于板载图像处理器。8T曾使用 `/dev/video2`，换插口或重新开机后编号可能改变。若 `fuser` 列出进程，先请使用者释放设备。

设备常见的属主和权限为 `root:video`、`0660`。若出现 `Cannot open video source`，先核对节点和实际访问权限。只有确认用户缺少权限时，才请管理员执行以下命令。

```bash
sudo usermod -aG video HwHiAiUser
```

退出SSH再重新登录，用 `id HwHiAiUser` 核对用户组，用 `id` 核对当前会话，再重新激活环境。官方Atlas开发板的一次实验中，重新登录后仍需拔插USB摄像头才能读到首帧。拔插后重新检查节点，避免使用 `chmod 666` 放开设备权限。

### 让摄像头处理60帧

先选相机支持的尺寸。若节点不同，替换下方的 `/dev/video0`。首次测试可用640×480，确认相机支持高清后再试1280×720。

```bash
python scripts/infer_om_camera.py \
  --source /dev/video0 --camera-width 640 --camera-height 480 \
  --camera-fps 30 --max-frames 60 --no-window
```

把手放在画面中间，等待程序自行退出。检查 `Processed 60 frames`、大于零的推理次数和平均耗时。默认异步模式可能跳过部分帧。加上 `--sync-infer` 可让每一帧等待推理完成。这个命令不显示也不保存画面。需要检查类别时，再看网页的检测框。若首帧超时，先降低分辨率，检查MJPG和YUYV是否可用，确认相机已经释放后再试。

```{=latex}
\Needspace{.36\textheight}
```

## WebRTC推流 {#webrtc-推流}

### 从开发板打开页面

已有服务时，直接打开老师提供的地址，跳过启动命令。自己启动服务时，在同一发行目录运行 `python scripts/webrtc_om_app.py --source /dev/video0`，按实际情况替换设备名。保持终端开启。在同一局域网的电脑浏览器打开程序打印的地址。端口默认从8080开始，已被占用时可能顺延。只有开发板地址正好为 `192.168.1.100` 且端口为8080时，才使用 `http://192.168.1.100:8080`。不要在电脑上用 `localhost` 代替开发板地址。

### 用彩条检查浏览器播放 {#case8-bars}

没有摄像头或暂时不方便拍摄时，先用彩条观察视频能否连续播放。在发行目录另开一个终端，使用带有 `drawtext` 滤镜的FFmpeg生成80秒的测试视频。已有 `pattern.avi` 时直接使用，命令中的 `-n` 会阻止覆盖。

```bash
ffmpeg -nostdin -n -loglevel error -f lavfi -i smptebars=size=640x480:rate=30 \
  -vf "drawtext=text='%{n}':x=20:y=420:fontsize=32:fontcolor=white" \
  -frames:v 2400 -c:v mpeg4 -q:v 4 pattern.avi
```

1. 在网页选择 `YOLOv10n_gestures.om`。把「摄像头」文本框里的设备名**替换为** `pattern.avi`，选择 `OpenCV`、`640 x 480`、`30 fps` 和 `CPU libx264`。
2. 点击「开始」。当「Peer」显示 `connected` 时，检查左下角帧号是否递增、NPU耗时是否更新。彩条中没有手，「检测目标」应为0。文件可能比实时播放更快读完，点击「停止」后可以重新开始。
3. 继续做实拍实验前，先点击「停止」，把「摄像头」改回实际设备名。只做回放的同学到这里即可结束推流。


### 从握拳到点赞

1. 查看顶端的「HTTP」，确认页面已连上服务。在「`OM 模型`」中选 `YOLOv10n_gestures.om`。如果看不到模型，先打开同一地址的 `/models` 检查列表。
2. 在「摄像头」**文本框**中填写刚核实的设备路径。将「采集分辨率」设为 `640 x 480`，「采集帧率」选 `30 fps`，「采集后端」选 `OpenCV`，「`摄像头 FourCC`」选相机支持的 `MJPG`。
3. 「`H.264 码率`」先选 `4000 kbps`。在本次两块教学板上，先选 `CPU libx264` 观察画面。在已确认支持硬件编码的环境中再选 `CANN VENC`。先保持 `Conf` 为0.25、`IoU` 为0.45、「推理间隔」为1。
4. 确认画面范围内没有旁人，再点击「开始」。观察「Peer」是否变为 `connected`，再看「画面尺寸」、FPS和NPU耗时是否更新。只有HTTP正常时，仍不能断定视频已接通。
5. 先把手移出画面，再依次握拳、竖起拇指和做出OK手势，每个动作保持两秒。观察框是否跟随手移动，标签是否依次接近 `fist`、`like`、`ok`，再看「检测目标」是否变化。误识别时先让手部完整入镜，减少遮挡和逆光。
6. 点击「停止」，确认视频停止、控件可以重新选择，再更换模型。需要保留错误信息时先记下首条错误。「清空」只清除网页日志。若服务由自己启动，实验结束后回到终端按 `Ctrl+C` 退出。

```{=latex}
\Needspace{.73\textheight}
```

### 怎样读懂运行界面

图19和图20分别来自两块开发板。先看顶部连接状态，再看左侧输入和编码选项。画面下方列出采集、推理、检测目标和画面尺寸。为保护隐私，这里用板端生成的彩条文件 `pattern.avi` 代替真实画面，明确选择CPU libx264。彩条下方的数字随帧变化，可以检查浏览器收到的是连续视频还是静止图。课堂实拍时请把「摄像头」填为实际设备节点。

![8T通过H.264传送合成视频时的运行页面](img8/gesture-8t.jpg){#fig:case8-video-b4 width=470px .center}

*图19　8T浏览器界面与彩条回放*

彩条中没有手，检测目标为0符合预期。文件解码可以快于摄像头采集，截图中的瞬时FPS也会随浏览器接收情况变化。读图时先分清左侧的请求值和画面下方的实际值，例如选项显示MJPG，而回放文件的实际编码可以是FMP4。

```{=latex}
\Needspace{.54\textheight}
```

![20T上使用彩条回放核对采集和推理状态](img8/gesture-20t.jpg){#fig:case8-video-b1 width=470px .center}

*图20　20T浏览器界面与彩条回放*

## 程序在两块开发板上怎样运行 {#src-experiment-case8-board-evidence}

### 验收顺序

把问题拆成四个可以分别回答的小问题。

1. **模型能运行吗？** 确认CANN环境和 `import acl`，再看无相机计时能否返回预期形状。
2. **能读到图像吗？** 先检查相机实际FourCC和帧率，再跑有限帧推理。读到0帧时，即使程序正常退出，也要先解决采集问题。
3. **能识别手势吗？** 用同一张测试图核对标签，再用不同手势观察框和分数。若单图正常、视频漏检，比较画面清晰度、手的大小和推理间隔。
4. **浏览器能连续收帧吗？** 观察Peer、视频和状态栏，确认实际使用的H.264编码器。只有HTTP返回200或模型列表可见，还没有验证视频连接。

20T上，按前面的异步命令采集60帧，程序执行了59次推理。改用同步模式，60帧都执行了推理。8T这次能列出USB摄像头，但等不到第一帧，降低分辨率后仍为0帧。同一块板能正确识别握拳测试图，因此应先检查USB连接和相机采集，再调检测阈值。两块板的相机实验都只在板端统计帧数和耗时。

两块板都在合成视频上建立了WebRTC连接，使用CPU libx264时浏览器收到640×480画面。换用CANN VENC，两块板在本次CANN 8.0.0、驱动25.2.0环境中均在创建编码通道时返回 `507018`。图21中，即使日志先出现 `connected`，编码器仍可能在随后初始化时报告错误，连接随之停止。

![硬件视频编码通道初始化失败时的网页日志](img8/gesture-venc.jpg){#fig:case8-venc width=525px .center}

*图21　WebRTC连接建立后出现的VENC通道错误*

遇到这种情况，记下首条错误码、板型、驱动和CANN版本，保留设备日志。若要定位问题，点击「停止」后手动选择「CPU libx264」，其他条件保持不变再试。能看到画面，说明可进一步检查硬件编码通道。软件编码成功不能证明硬件编码正常。

### 官方Atlas开发板验证 {#官方-atlas-开发板验证}

官方Atlas 200I A2（310B4）已有完整运行记录。将用户加入video组，重新登录并拔插摄像头后，程序从 `/dev/video0` 读取MJPG，NPU执行OM，CANN VENC完成H.264编码，浏览器通过WebRTC持续收到视频。该机使用Ubuntu 22.04.5 LTS、内核 `6.6.0-72.0.0.76.h914.eulerosv2r15.ascend.aarch64`、固件 `7.8.0.5.216`、驱动及npu-smi `25.5.0`（驱动内部版本 `V100R001C23SPC005B219`）、CANN `9.2.0-beta.2`。系统未单列HDK版本。

香橙派8T的一次实验用 `YOLOv10n_gestures.om` 采集5帧、推理4次，平均耗时90.31毫秒。显式改用CPU libx264后，1280×720视频显示14.3 FPS，NPU耗时87.5毫秒。前者来自短时采集，后者来自运行中的页面，不能与前面固定输入的模型计时混在一起。旧系统上另有CANN 7.0独立编码成功的记录。新系统出现过 `iommu_map failed -34`，涉及编码通道缓冲区的内存映射，详细记录见[编码与系统版本对照](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/05-known-issues-and-version-compatibility.md)。

### 为什么能打开网页却没有视频

图22和图23保留了较早的双板页面。比较图19和图20，找出能证明视频已送达的两个变化。请观察Peer和画面尺寸。

![8T版实时手势识别页面](img8/case8-board-8t-ui.png){#fig:case8-idle-8t width=535px .center}

*图22　8T服务启动后的页面*

![20T版实时手势识别页面](img8/case8-board-20t-ui.png){#fig:case8-idle-20t width=535px .center}

*图23　20T服务启动后的页面*

当时两板均使用CANN 8.0.0、驱动25.2.0和Python 3.9.2，健康状态显示Alarm。两端HTTP服务均能启动，`/health` 返回200和 `status=ok`，`/models` 均列出4个OM。8T有 `/dev/video2` 和 `/dev/video3`，启动时指定 `--source /dev/video2`。20T有 `/dev/video0` 和 `/dev/video1`，选择前者。两端都曾读出3帧形状为 `480×640×3` 的图像。页面配置为CPU libx264，截图时还未建立Peer连接。这组记录说明设备编号会变化，也说明待机页面和播放中的页面要分开看。

```{=latex}
\Needspace{.60\textheight}
```

## 独立部署与模型转换 {#case8-convert}

已有可用服务时可跳过本节。自行部署时，先取运行程序，再选择下载原生 OM 或自行转换，最后安装到新的发行目录。两条路线使用不同的空工作目录，避免覆盖模型。

### 在新板上准备同一份程序

本案例使用[HaGRID 团队在 HaGRIDv2 上训练的 YOLOv10 模型](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/README.md#models)。课程使用从原作者权重导出的ONNX。两块板可以下载同一份ONNX，各自在板端运行ATC，生成适合本机芯片的OM。

![同一份ONNX分别编译为两种芯片的原生OM](img8/gesture-deploy.png){#fig:case8-deploy width=485px .center}

*图24　下载并校验ONNX，在目标芯片上转换和验证OM*

1. **获取程序。** 请ChatGPT或DSH按[固定版本](https://github.com/zhouxzh/Ascend310B/tree/3a27fb1c4d4b0c7e557236602e187eb31e47cd83/samples/case8)将程序提取到板端工作目录 `workspaces/case8/source-3a27fb1`，保留 `case8.tar`，同时从该提交提取 `samples/download_case_models.py` 到工作目录。具体命令见[部署与测试](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/04-deployment-and-testing.md)。
2. **选择模型。** [案例8模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/2e8a601c192a800b09fce590d7edfc1281703e8e/case8)提供四份ONNX、标签、元数据和两套板端OM。先用轻量手势模型 `YOLOv10n_gestures` 练习转换。只想运行程序时，可按[下载原生OM的步骤](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/models/README.md)选择 `8T` 或 `20T` 目录，跳过ATC。
3. **确认芯片。** 在同一板端终端激活 `ascend` 环境，加载CANN，执行 `npu-smi info`。8T应显示310B4，20T应显示310B1。

### 直接下载双板模型 {#case8-download}

按上一步的部署说明提取程序后，在板端工作目录执行。8T 和 20T 各使用自己的目录。

```bash
cd /home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1 || exit 1
TIER=8T  # 20T 开发板改为 20T
python download_case_models.py --case 8 --tier "$TIER" --output models
python download_case_models.py --case 8 --tier "$TIER" --output models --check
```

脚本默认使用 HF Mirror，镜像未同步时执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。每块板应校验 16 个文件，四个模型各有 ONNX、OM、标签和元数据。`--check` 按固定清单离线复核字节数和 SHA-256。若校验失败，请检查算力和版本，保留原文件。

下载成功后直接[安装到新版本](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/04-deployment-and-testing.md#从工作目录安装到新版本)。要在网页切换四个模型，请选用安装示例中的四模型列表。返回[环境检查](#case8-env)时，将示例路径末尾的 `4eb2012-lab1` 换为 `3a27fb1-study1`。

### 下载并校验ONNX（选做）

在板端工作目录执行下列命令。这里通过HF Mirror下载固定版本。标签决定如何解释类别编号，元数据记录输入名称和尺寸，两者都要与ONNX匹配。

```bash
cd /home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1 || exit 1
(
set -e
cd models
rev=2e8a601c192a800b09fce590d7edfc1281703e8e
url=https://hf-mirror.com/zhouxzh/Ascend310B-Models/resolve/$rev/case8
m=YOLOv10n_gestures
for path in "onnx/$m.onnx" "labels/${m}_labels.txt" "metadata/${m}_metadata.json"; do
  file=${path##*/}
  test ! -e "$file" || continue
  curl -fsSL -C - --retry 2 --connect-timeout 15 "$url/$path" -o "$file.part"
  mv -n "$file.part" "$file"
done
sha256sum -c - <<'EOF'
69f2db691a40dd578993d799e3934370f913ddedabeef2f0459d57071a441156  YOLOv10n_gestures_labels.txt
dffc1f3182648f6b1afaa08a129aecea690cc1afd45cabf57cf57899bf3ff184  YOLOv10n_gestures_metadata.json
6b20d9077bb22e9e74cd09cfaef47e4a68d860bb3a3a32e8c9b1e36db7aec49c  YOLOv10n_gestures.onnx
EOF
)
```

确认三个文件都显示 `OK`。下载中断可重跑上面的命令续传。若镜像暂时不可用，将地址中的 `hf-mirror.com` 改成 `huggingface.co`。摘要不符时停止转换，先核对文件版本，在空目录重新下载。使用自己导出的模型时，应按[导出与校验说明](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/03-model-dataset-and-conversion.md)另行核对摘要。

### 在目标板上转换（选做）

ATC将ONNX计算图编译成适合目标芯片的OM。继续在工作目录执行。8T使用下面的设置，20T将第一行改为 `soc=Ascend310B1`。先按前文的方法准备好 `inputs/fist.jpg`。

```bash
soc=Ascend310B4
(
set -e
export MAX_COMPILE_CORE_NUMBER=1 MULTI_THREAD_COMPILE=0 TBE_PARALLEL_COMPILER=1
test ! -e models/YOLOv10n_gestures.om
SOC_VERSION="$soc" bash scripts/atc_convert.sh models/YOLOv10n_gestures.onnx
test -s models/YOLOv10n_gestures.om
python scripts/infer_om_camera.py --model models/YOLOv10n_gestures.om \
  --source inputs/fist.jpg --once --no-window
)
```

检查ATC输出的芯片名和输入形状 `images:1,3,640,640`，确认生成同名OM。两块板用本章的握拳图运行轻量手势模型，均得到类别14（`fist`），置信度约94.34%。若同名OM已存在，请换用新的工作目录，保留原模型。

最后按[安装到新版本的步骤](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/04-deployment-and-testing.md#从工作目录安装到新版本)将程序、OM、标签和元数据放进发行目录，再回到[环境检查](#case8-env)，将示例目录末尾换为 `3a27fb1-study1` 后完成计时和网页实验。

### 下载并校验测试数据（选做） {#case8-data}

只看握拳图或彩条视频时，无需下载数据集。复现图12至图15时，先在独立工作目录下载并校验数据脚本。脚本与数据各自固定版本，下面的命令只需执行一次。确认显示 `fetch8.py: OK` 再继续。

```bash
(
  set -e
  base=${HF_ENDPOINT:-https://hf-mirror.com}/datasets/zhouxzh/Ascend310B-Datasets
  rev=90037e3b3450963f0608ac5f31d0777b9e0de82c
  if [ ! -e fetch8.py ]; then
    curl -fsSL --retry 3 "$base/resolve/$rev/download_case_datasets.py" -o fetch8.py.part
    echo '84b8aae24f9991814b4c5dca8c2989f4a1caf3e015bd9df8e931b4b75c07734f  fetch8.py.part' | sha256sum -c -
    mv -n fetch8.py.part fetch8.py
  fi
  echo '84b8aae24f9991814b4c5dca8c2989f4a1caf3e015bd9df8e931b4b75c07734f  fetch8.py' | sha256sum -c -
)
```

按需选择一组命令。HaGRIDv2 只从 HF 下载索引和标注，再从原作者服务器分段读取 340 张图，约 468 MB。石头剪刀布包直接包含 100 张验证图和 160 个框。两组数据都支持离线复核。

```bash
# HaGRIDv2 官方 test 子集
python fetch8.py --case 8 --output hagrid-v1
python fetch8.py --case 8 --output hagrid-v1 --check

# 石头、剪刀、布
python fetch8.py --case 8 --subset rps100 --output rps-val
python fetch8.py --case 8 --subset rps100 --output rps-val --check
```

HaGRID 的图片由原站分段提供。若连接中断，保留 `hagrid-v1` 目录，重新执行不带 `--check` 的下载命令，脚本会复核并复用已下载的图片。全部下载完成后再运行 `--check`。更换 HF 镜像只能改变索引的下载来源。

## 实验练习

- **改变距离。** 固定光照和动作，分别在近、中、远三个位置各做5次握拳。记录每个位置出现正确标签的次数，解释结果和P3特征图的关系。
- **区分两个阈值。** 固定同一输入，将Conf从0.25调至0.50，记录被过滤的候选。恢复原值后再单独改变IoU阈值，观察重叠框。若没有重叠候选，说明这次输入为什么难以观察到NMS的效果。
- **让动作只触发一次。** 用ChatGPT或DSH设计一条规则，连续三次识别为握拳才触发翻页，松开后才能再次触发。用一串模拟标签验证连续握拳只触发一次，再插入一次误识别，解释「推理间隔」如何影响响应时间。

回到开头的问题，一张图只能说明某一瞬间的手势。可靠的控制动作还要结合连续检测结果、响应时间和误触发代价。需要继续研究实现时，可从[工程文档入口](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/README.md)查阅[项目设计](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/01-project-design.md)、[程序解析](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/02-program-analysis.md)、[模型与数据集](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/03-model-dataset-and-conversion.md)及[部署与测试](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case8/docs/04-deployment-and-testing.md)。
