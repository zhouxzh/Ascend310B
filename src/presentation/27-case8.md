---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "案例 8：实时手势识别"
---

<!-- _class: cover -->

# 案例 8：实时手势识别

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从一张握拳图到浏览器里的实时检测框

<div class="source"><a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html">案例教程</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/case8">配套程序</a></div>

<!--
先让学生说出举手和握拳对应的不同任务，再看计分和浏览器收帧。
-->

---

<!-- _class: visual -->

## 举起一只手，程序要回答哪两个问题？

<figure><img src="../experiment/img8/gesture-task.png" alt="整图分类、手部定位与手势检测的输出" style="width:100%;max-height:400px;object-fit:contain"></figure>

用框标出手的位置，用标签说明动作。要让课件只翻一页，还需要判断动作持续了多久。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#项目简介">图1　整图分类、手部定位与手势检测的输出</a></div>

<!--
先让学生举手，再换成两人同时举手。整图分类无法把每个动作定位到对应的手。本案例做到检测和显示，翻页控制作为扩展练习。
-->

---

## 从一个检测框开始做三次验证

1. 在同一张握拳图上比较 ONNX 和本板 OM 的输出。
2. 用带标注的图检查漏检与误检，换一组图片再试。
3. 把固定输入的推理耗时和浏览器的实际收帧情况分开记录。

准备一块 8T 或 20T 开发板、配套电源和同一局域网的电脑。没有 USB 摄像头时可用公开图片和彩条视频。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#项目简介">查看对应步骤与说明</a></div>

<!--
相机建议支持 MJPG、640×480 和 30 帧/秒。只让手进入取景范围，不采集或展示旁人。
-->

---

<!-- _class: section -->

# 01

## 从手指轮廓到手势标签

<!-- 先选任务，再沿 YOLOv10 的主干、融合和检测头追踪一只手。 -->

---

## 先选检测任务，再选网络规模

| 模型 | 观察什么 | 标签表 |
| --- | --- | --- |
| YOLOv10n_gestures | 动作与位置 | 34 项 |
| YOLOv10x_gestures | 动作与位置 | 34 项 |
| YOLOv10n_hands | 每只手的位置 | 34 项 |
| YOLOv10x_hands | 每只手的位置 | 48 项 |

先用轻量的 n 模型。识别动作选 `gestures`，统计手的数量选 `hands`。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#模型与数据集">查看对应步骤与说明</a></div>

<!--
标签项数来自导出文件，不能推断定位模型有多少种动作识别能力。索引 3 在两份标签表中分别对应 point 与 right_holy。
-->

---

<!-- _class: visual -->

## YOLOv10n 在三个尺度上找手

<figure><img src="../experiment/img8/case8-yolov10n-gestures-textbook.png" alt="YOLOv10n手势模型的主干、FPN与PAN融合以及一对一检测头" style="width:100%;max-height:400px;object-fit:contain"></figure>

输入为 640 × 640 的图像。主干提取特征，融合网络交换信息，检测头预测位置和类别。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-yolov10n-architecture">图2　YOLOv10n手势模型的主干、FPN与PAN融合以及一对一检测头</a></div>

<!--
沿图从上到下读。三路输出的通道数是 64、128、256。x 模型相应为 320、640、640。
-->

---

<!-- _class: visual -->

## 远处的手在特征图上还剩几格？

<figure><img src="../experiment/img8/gesture-backbone.png" alt="主干网络的三个特征尺度" style="width:100%;max-height:400px;object-fit:contain"></figure>

一只宽 40 像素的手，在 P3、P4、P5 上分别约占 5 格、2.5 格和 1.25 格。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#主干网络怎样保留手指细节">图3　主干网络的三个特征尺度</a></div>

<!--
三层步幅分别为 8、16、32。让学生说出哪一层更容易保留指缝信息。
-->

---

<!-- _class: visual -->

## C2f 如何同时保留边缘与组合特征？

<figure><img src="../experiment/img8/gesture-c2f.png" alt="C2f的通道拆分、瓶颈块与拼接" style="width:100%;max-height:400px;object-fit:contain"></figure>

沿短路径保留局部细节，再把各个瓶颈块的输出拼接起来，用 1 × 1 卷积混合通道。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#主干网络怎样保留手指细节">图4　C2f的通道拆分、瓶颈块与拼接</a></div>

<!--
图中示范两个瓶颈块。请数一数参与最后一次拼接的分支。
-->

---

<!-- _class: visual -->

## SCDown 把通道变换和下采样分开

<figure><img src="../experiment/img8/gesture-scdown.png" alt="SCDown的逐点卷积与逐通道下采样" style="width:100%;max-height:400px;object-fit:contain"></figure>

逐点卷积先混合通道，逐通道卷积再以步幅 2 缩小空间尺寸。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#主干网络怎样保留手指细节">图5　SCDown的逐点卷积与逐通道下采样</a></div>

<!--
比较 P3 与 P4 的高度、宽度和通道数。主干末端的 SPPF 汇集不同范围的信息，PSA 只在部分通道计算注意力。
-->

---

<!-- _class: visual -->

## 融合网络如何兼顾远近两只手？

<figure><img src="../experiment/img8/gesture-neck.png" alt="主干特征与双向特征融合" style="width:100%;max-height:400px;object-fit:contain"></figure>

FPN 将深层的形状信息传向高分辨率特征图，PAN 再把定位细节传回低分辨率特征图。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#特征融合怎样兼顾远近两只手">图6　主干特征与双向特征融合</a></div>

<!--
从绿色节点追踪三条送往检测头的路径。上采样和下采样后才能拼接对应尺度的特征。
-->

---

<!-- _class: visual -->

## 训练用两个分支，推理保留哪一个？

<figure><img src="../experiment/img8/gesture-dual.png" alt="一对多与一对一分支的训练和导出" style="width:100%;max-height:400px;object-fit:contain"></figure>

一对多分支让更多位置参与学习。一对一分支为每个目标选择一个位置，减少重复预测。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#为什么训练时有两个检测分支">图7　一对多与一对一分支的训练和导出</a></div>

<!--
部署图保留一对一分支。模型可以直接输出候选，网页另外执行了统一 NMS。
-->

---

<!-- _class: visual -->

## 8,400 个位置怎样变成 300 行候选？

<figure><img src="../experiment/img8/gesture-head.png" alt="三个尺度的分类和边框回归" style="width:100%;max-height:400px;object-fit:contain"></figure>

每行依次记录两个角的坐标、分数和类别索引。300 是输出容量，画面中的手通常远少于这个数。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#一个检测框怎样生成">图8　三个尺度的分类和边框回归</a></div>

<!--
80² + 40² + 20² = 8400。回归分支将每条边的 16 个离散值归一化并加权求和。Top-K 选出得分靠前的候选。
-->

---

<!-- _class: visual -->

## 把检测框画回 1280 × 720 的原图

<figure><img src="../experiment/img8/gesture-letterbox.png" alt="原图到模型输入和坐标逆变换" style="width:100%;max-height:400px;object-fit:contain"></figure>

先减去顶部的 140 行补边，再除以缩放系数 0.5。模型中的 (160, 230) 对应原图的 (320, 180)。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#把检测框画回原图">图9　原图到模型输入和坐标逆变换</a></div>

<!--
原图先缩到 640×360。若直接乘 2，纵坐标会偏下 280 像素。两个角都要恢复并限制在原图内。
-->

---

<!-- _class: section -->

# 02

## 从六张测试图到双板精度与耗时

<!-- 先核对转换，再说明不同数据集、计分方式和测速范围。 -->

---

<!-- _class: visual -->

## 两个框重叠，是否应该删掉一个？

<figure><img src="../experiment/img8/gesture-nms.png" alt="两个不同类别重叠框的抑制结果" style="width:100%;max-height:400px;object-fit:contain"></figure>

两个不同标签的框，IoU 约为 0.68。阈值取 0.45 时，统一 NMS 只留下高分框。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#重叠的两个框为何少了一个">图10　两个不同类别重叠框的抑制结果</a></div>

<!--
两个 100×100 的框在两个方向各错开 10 像素。交集 8100，并集 11900。按类别抑制时两个框都会保留。
-->

---

<!-- _class: visual -->

## 同一张握拳图，转换后标签变了吗？

<figure><img src="../experiment/img8/gesture-delta.png" alt="两种芯片上四个模型与ONNX的最高分偏差" style="width:100%;max-height:400px;object-fit:contain"></figure>

8T 轻量手势模型的最高分从 0.9441 变为 0.9434，标签仍是 `fist`。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#同一张图转换前后会得到什么结果">图11　两种芯片上四个模型与ONNX的最高分偏差</a></div>

<!--
每个模型在两板各测六张公开图片，最高分标签均与对应 ONNX 一致。图中比较最高分绝对差的均值，不能作为检测精度。
-->

---

## 正确的 ok 为什么会被过滤？

同一只手的两个候选框都与标注框重合约 76%。分数均超过 0.25。

| 离线处理方式 | 留下的预测 | 结果 |
| --- | --- | --- |
| 免 NMS | grabbing 0.303、ok 0.287 | 同一位置两个标签 |
| 统一 NMS | grabbing 0.303 | 漏掉正确的 ok |
| 按类别 NMS | grabbing 0.303、ok 0.287 | 跨类别不互相抑制 |

网页默认统一 NMS。调整 IoU 阈值和切换抑制方式是两种实验。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-hagrid">查看对应步骤与说明</a></div>

<!--
本例来自 8T 的 YOLOv10n_gestures。网页可以调阈值，三种策略在离线脚本中对照。
-->

---

<!-- _class: visual -->

## HaGRIDv2 子集上找回了多少手势？

<figure><img src="../experiment/img8/gesture-hagrid-gestures.png" alt="双板手势模型在三种后处理下的精度对照" style="width:100%;max-height:400px;object-fit:contain"></figure>

官方 test 每类固定抽 10 张，共 340 张。轻量模型使用统一 NMS，找回 408 个标注中的 406 个。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-hagrid">图12　双板手势模型在三种后处理下的精度对照</a></div>

<!--
精确率为 406/413，即 98.31%，召回率为 406/408，即 99.51%。两板独立计算，结果一致。mAP50–95 对十档匹配阈值求均值。
-->

---

<!-- _class: visual -->

## 双手比心，标一个框还是两个框？

<figure><img src="../experiment/img8/gesture-hagrid-hands.png" alt="双板手部定位模型在三种后处理下的精度对照" style="width:100%;max-height:400px;object-fit:contain"></figure>

同一组图有 408 个手势框、478 个单手框。x_hands 加入 NMS 后，误检由 13 个降到 7 个。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-hagrid-hands">图13　双板手部定位模型在三种后处理下的精度对照</a></div>

<!--
双手比心作为动作标一个框，按手定位时标两个。手部定位合并为单类，统一与按类别抑制结果相同。
-->

---

<!-- _class: visual -->

## 画出框就算认对了吗？

<figure><img src="../experiment/img8/gesture-predictions.jpg" alt="张掌、剪刀和握拳的人工标注与模型预测" style="width:100%;max-height:400px;object-fit:contain"></figure>

左图预测为张掌，但 IoU 只有 0.459，未达到 0.50。右下图两只手都握拳，模型只认对一只。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-predictions">图14　张掌、剪刀和握拳的人工标注与模型预测</a></div>

<!--
蓝色实线为 8T 轻量手势模型预测，橙色虚线为标注。图源 rock-paper-scissors-2，CC BY 4.0，采用 Xuban 整理版的第 46、84、90 张验证图，叠加标注和预测后组合。原始数据 https://universe.roboflow.com/rock-paper-scissors-2/rock-paper-scissors-bwev7 ，署名许可 https://creativecommons.org/licenses/by/4.0/ 。
-->

---

<!-- _class: visual -->

## 换成石头剪刀布，召回率为何只有 7.50%？

<figure><img src="../experiment/img8/gesture-accuracy.png" alt="四个模型在两块开发板上的精确率、召回率与平均精度均值" style="width:100%;max-height:400px;object-fit:contain"></figure>

100 张图中有 160 个标注。轻量模型报出 14 个三类预测，12 个匹配，精确率 85.71%，召回率 7.50%。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-accuracy">图15　四个模型在两块开发板上的精确率、召回率与平均精度均值</a></div>

<!--
只改变抑制方式后匹配数从 12 到 13。只将输入顺时针转 90 度，再恢复框坐标，匹配数增至 33。应检查拍摄方向、标签映射和标注范围。
-->

---

<!-- _class: visual -->

## 用相同输入比较四个模型的推理耗时

<figure><img src="../experiment/img8/gesture-p50.png" alt="四个模型在两块板上的推理耗时中位数" style="width:100%;max-height:400px;object-fit:contain"></figure>

轻量手势模型的中位耗时为 8T 28.38 ms、20T 24.05 ms。大型模型分别为 220.97 ms 和 166.86 ms。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-latency">图16　四个模型在两块板上的推理耗时中位数</a></div>

<!--
两块板使用各自原生 OM、CANN 8.0.0、全零 FP32 输入。预热 5 次，3 组各 20 次。计时包含 infer 内的数据搬运。
-->

---

<!-- _class: visual -->

## 每秒 30 帧，单次推理能跟上吗？

<figure><img src="../experiment/img8/gesture-p95.png" alt="四个模型在两块板上的推理耗时第95百分位数" style="width:100%;max-height:400px;object-fit:contain"></figure>

每帧间隔约 33.3 ms。轻量手势模型的 P95 为 8T 28.51 ms、20T 24.69 ms。还要给采集、绘制和编码留时间。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-latency">图17　四个模型在两块板上的推理耗时第95百分位数</a></div>

<!--
P95 只反映模型调用。显示帧率和检测更新频率取决于完整程序。请学生比较中位数与较慢的调用。
-->

---

<!-- _class: section -->

# 03

## 从单图推理到浏览器收帧

<!-- 先看视频链路，再选择已安装的服务或自行部署。 -->

---

<!-- _class: visual -->

## 浏览器收到的画面经过了哪些步骤？

<figure><img src="../experiment/img8/case8-webrtc-flow-textbook.png" alt="从USB摄像头、OM推理和结果绘制到H.264编码与WebRTC播放" style="width:100%;max-height:400px;object-fit:contain"></figure>

推理线程取新帧，绘图线程使用最近的检测结果。手移动很快时，检测框可能暂时落在手的后面。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#系统流程">图18　从USB摄像头、OM推理和结果绘制到H.264编码与WebRTC播放</a></div>

<!--
采集、推理和渲染可以独立运行。CPU libx264 和 CANN VENC 只改变编码路径，手势检测都在 NPU 上完成。
-->

---

## 用 ChatGPT 或 DSH 确认板端环境

- **ChatGPT** 有板端连接权限时，先核对目标和执行预览。只有对话权限时，按生成的命令在 SSH 终端逐项检查。
- **DSH** 选择对应的 8T 或 20T 目标，确认 SSH 用户、工作目录和操作权限。

> 先只读列出芯片、ascend 环境、CANN、模型和相机节点。确认后计时 20 次，采集 60 帧。只返回数字和错误，不保存或上传相机画面。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#用chatgpt或dsh准备实验">查看对应步骤与说明</a></div>

<!--
不修改系统权限，不停止其他进程，不替换编码器。若已有服务，使用现有地址，避免重复启动。
-->

---

## 先确认自己在哪个目录操作

1. 已有服务时，向老师确认网址和模型，直接打开网页。
2. 在 `~/Ascend310B/samples/case8` 检查模型、标签和元数据。
3. 新板先按教材克隆仓库，再进入案例目录下载本板模型。

8T 对应 310B4，20T 对应 310B1。两套 OM 分开存放。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-convert">查看对应步骤与说明</a></div>

<!--
下载和启动都在同一案例目录执行。模型同名不等于芯片相同。
-->

---

## 新板可以直接下载原生 OM

在板端激活 `ascend` 并加载 CANN，脚本自动识别算力。

```bash
cd ~/Ascend310B/samples/case8
python scripts/download_models.py
python scripts/download_models.py --check
```

每板校验 12 个文件，四款模型各有 OM、标签和元数据。

手动转换时加 `--onnx` 下载源模型。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-download">查看对应步骤与说明</a></div>

<!--
固定 HF 版本 b1a498e2af91da8e44aec6e7569d3c5ac743190f。默认使用 HF Mirror。脚本按固定清单检查大小和 SHA-256，--check 可离线使用。
-->

---

<!-- _class: visual -->

## 选做：从同一份 ONNX 编译两套 OM

<figure><img src="../experiment/img8/gesture-deploy.png" alt="同一份ONNX分别编译为两种芯片的原生OM" style="width:100%;max-height:400px;object-fit:contain"></figure>

只在目标板执行 ATC。转换前检查芯片和输入名称，另用空目录，避免覆盖已下载的 OM。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-convert">图24　同一份ONNX分别编译为两种芯片的原生OM</a></div>

<!--
8T 使用 Ascend310B4，20T 使用 Ascend310B1。转换后核对输出文件并运行同一张握拳图。
-->

---

## 在案例目录检查 Python、CANN 和模型

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -c "import sys, acl, cv2, aiortc, av; print(sys.executable, acl.__file__)"
npu-smi info
python scripts/download_models.py --check
```

检查 Python 来自 ascend 环境，并找到同名前缀的 OM、标签和元数据。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-env">查看对应步骤与说明</a></div>

<!--
课程使用 Python 3.9.25。后续命令沿用这个终端。若无法导入 acl，先确认同一终端已加载 CANN。
-->

---

<!-- _class: center -->

## 复现两组手势实验要下载哪些数据

在 samples/case8 执行。只做单图推理时可跳过本页。

```bash
python scripts/download_datasets.py
python scripts/download_datasets.py --check
python scripts/download_datasets.py --subset rps100
python scripts/download_datasets.py --subset rps100 --check
```

- HaGRIDv2 官方测试子集共 340 张。HF 提供索引，图片从原站获取。
- 石头剪刀布包包含 100 张图和 160 个框，用于观察跨数据集表现。

---

## 先关着摄像头，检查模型能不能运行

```bash
python scripts/infer_om_camera.py \
  --benchmark-runs 20 --warmup-runs 5 --print-model-info
```

- 输入应为 `(1, 3, 640, 640)`，输出应为 `(1, 300, 6)`。
- 找到 `benchmark runs=20`，记录平均、最短和最长耗时。

这次快速检查只有 20 次。复现前面的 P50 和 P95 时，要按三组各 20 次重新计时。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#om-推理">查看对应步骤与说明</a></div>

<!--
模型无法加载时先查目标芯片与 CANN。全零输入只能检查推理能否运行及其耗时。
-->

---

## 用一张握拳图检查类别和分数

按教材下载并校验公开图片，看到 `inputs/fist.jpg: OK` 后执行。

```bash
python scripts/infer_om_camera.py \
  --source inputs/fist.jpg --once --no-window
```

两板轻量手势模型均得到类别索引 14，对应 `fist`，置信度约 94.34%。

若框的位置合理而类别总是错位，先检查同名标签表。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#om-推理">查看对应步骤与说明</a></div>

<!--
使用 MediaPipe 的公开 fist.jpg。不要用一张图的置信度代替验证集的精确率。
-->

---

## 摄像头能列出来，也要确认能读到帧

```bash
v4l2-ctl --list-devices
id
v4l2-ctl -d /dev/video0 --list-formats-ext
fuser /dev/video0
```

确认节点属于 USB 摄像头，支持所选尺寸和像素格式。若有其他程序占用，先请使用者释放设备。

同一只摄像头重新插拔后编号可能变化。8T 曾使用 `/dev/video2`。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#摄像头权限">查看对应步骤与说明</a></div>

<!--
不要对所有用户开放设备权限。若管理员调整 video 组，重新登录后检查当前会话权限。MJPG 是 JPEG 压缩帧，YUYV 是未压缩像素。
-->

---

## 采集 60 帧，一定会推理 60 次吗？

```bash
python scripts/infer_om_camera.py \
  --source /dev/video0 --camera-width 640 --camera-height 480 \
  --camera-fps 30 --max-frames 60 --no-window
```

20T 实测采集 60 帧，异步推理 59 次。加上 `--sync-infer` 后，60 帧都执行了推理。

8T 本次未读到首帧。单图推理已成功，先检查 USB、设备节点和采集格式。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#src-experiment-case8-board-evidence">查看对应步骤与说明</a></div>

<!--
读到 Processed 60 frames 后还要查看推理次数。异步模式可能跳帧，不保存画面。无摄像头时继续彩条实验。
-->

---

<!-- _class: section -->

# 04

## 用彩条和真实手势检查 WebRTC

<!-- 依次检查服务、收帧、编码器和动作。静态界面作为故障对照。 -->

---

## 先让浏览器收到一段可重复的视频

在案例目录生成带帧号的彩条视频。已有 `pattern.avi` 时跳过第一条。

```bash
ffmpeg -nostdin -n -loglevel error -f lavfi \
  -i smptebars=size=640x480:rate=30 \
  -vf "drawtext=text='%{n}':x=20:y=420:fontsize=32:fontcolor=white" \
  -frames:v 2400 -c:v mpeg4 -q:v 4 pattern.avi
python scripts/webrtc_om_app.py --source /dev/video0
```

保持终端开启，在电脑浏览器打开服务打印的开发板地址和端口。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-bars">查看对应步骤与说明</a></div>

<!--
需要带 drawtext 的 FFmpeg。已有服务时不要重复启动。端口通常从 8080 开始。网页点击开始前用 pattern.avi 替换设备名。
-->

---

<!-- _class: visual -->

## 8T 彩条回放：先看帧号是否递增

<figure><img src="../experiment/img8/gesture-8t.jpg" alt="8T通过H.264传送合成视频时的运行页面" style="width:100%;max-height:400px;object-fit:contain"></figure>

「摄像头」填 `pattern.avi`，选择 OpenCV、640 × 480、30 fps 和 CPU libx264，再点「开始」。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-bars">图19　8T通过H.264传送合成视频时的运行页面</a></div>

<!--
选择 YOLOv10n_gestures.om。用合成视频保护隐私。Peer 应为 connected，左下角帧号和 NPU 耗时持续更新。
-->

---

<!-- _class: visual -->

## 20T 彩条回放：没有检测框是正常的吗？

<figure><img src="../experiment/img8/gesture-20t.jpg" alt="20T上使用彩条回放核对采集和推理状态" style="width:100%;max-height:400px;object-fit:contain"></figure>

彩条中没有手，检测目标为 0 符合预期。核对实际画面尺寸和推理耗时，再点「停止」。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#case8-bars">图20　20T上使用彩条回放核对采集和推理状态</a></div>

<!--
两板都在 CPU libx264 模式下收到 640×480 视频。文件的实际编码可以是 FMP4。瞬时 FPS 与推理次数不同。
-->

---

## 把彩条换成手，观察三次动作

1. 点「停止」，在「OM 模型」选 `YOLOv10n_gestures.om`。「摄像头」填已核实的设备路径。
2. 选 OpenCV、640 × 480、30 fps、MJPG 和 CPU libx264。码率 4000 kbps，Conf 0.25，IoU 0.45，推理间隔 1。
3. 确认只有手入镜再点「开始」。握拳、点赞、比 OK，各保持两秒，观察 `fist`、`like`、`ok` 和检测框。

结束时点「停止」释放设备。「清空」只清除日志。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#webrtc-推流">查看对应步骤与说明</a></div>

<!--
MJPG 须由相机支持，DVPP JPEGD 需要 MJPG 输入。摄像头不可用时不要将彩条回放记为真实相机成功。
-->

---

<!-- _class: visual -->

## Peer 已连接，为什么画面又停了？

<figure><img src="../experiment/img8/gesture-venc.jpg" alt="硬件视频编码通道初始化失败时的网页日志" style="width:100%;max-height:400px;object-fit:contain"></figure>

两板在本次环境中创建 VENC 通道时返回 507018。点「停止」，只改为 CPU libx264 再试。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#src-experiment-case8-board-evidence">图21　硬件视频编码通道初始化失败时的网页日志</a></div>

<!--
CANN 8.0.0、驱动 25.2.0。硬件编码需要 NV12，VENC 报错时服务停止，不会自行切换。手动选择 CPU 编码后仍由 NPU 做检测。
-->

---

## 同一款芯片，编码结果为何不同？

| 实验环境 | 实际观察 |
| --- | --- |
| 官方 Atlas 200I A2，CANN 9.2.0-beta.2，驱动 25.5.0 | MJPG 采集、OM 检测、VENC 编码和浏览器收帧均完成 |
| 教学板 8T 和 20T，CANN 8.0.0，驱动 25.2.0 | 合成视频用 libx264 可播放，VENC 通道创建失败 |

切换系统版本、驱动或输入源时，分别记录设备、首条错误和实际使用的编码器。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#官方-atlas-开发板验证">查看对应步骤与说明</a></div>

<!--
官方 Atlas 使用 Ubuntu 22.04.5，固件 7.8.0.5.216。香橙派 20241128 系统曾完成硬件编码，20250925 系统在 CANN 8.0 和 9.0 均出现过 507018 和 IOMMU 映射异常。不同环境的结果分开记录。
-->

---

## 课堂练习：一次只改变一个条件

- **换模型**　同一幅图从 n 换到 x，记录框、分数与推理时间。
- **改阈值**　固定 IoU，把 Conf 从 0.25 改为 0.50。恢复 Conf 后再单独改 IoU，解释消失的框。
- **换输入**　分别写下单图、彩条和相机最先出现异常的位置，以及下一步要查的信号。

最后回答：网页能打开、模型能推理、浏览器收到视频，分别要看什么？

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case8.html#实验练习">查看对应步骤与说明</a></div>

<!--
提交算力、模型、输入来源、推理次数与耗时、Peer 状态、实际编码器。不要提交私人相机画面。没有相机时只记录单图和彩条。
-->
