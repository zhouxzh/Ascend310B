---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "第6章：DVPP图像与视频处理"
---

<!-- _class: cover -->

# 第6章：DVPP图像与视频处理

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从NV12数据到DVPP媒体处理



<!--
本讲的流程是媒体数据如何经过 DVPP 通道、内存约束和异步回调，而不是背一组 API 名称。
-->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 理解DVPP通道与异步回调
- 掌握NV12、stride与缓冲区约束
- 对照VENC、VDEC、VPC与JPEG的能力
- 用分层验证排查媒体链

> 本讲步骤：看数据格式 → 建硬件通道 → 记录处理结果


<!--
让学生用箭头表示压缩码流和原始图像的转换方向。
-->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**DVPP 编程模型**" -->


<!-- _class: section -->

# 01

## DVPP编程模型

---

<!-- _class: center -->

## DVPP把媒体处理放到专用单元

DVPP处理图像和视频的格式转换、缩放、裁剪与编解码，不承担神经网络图执行。

| 模块 | 主要职责 | 典型输入与输出 |
|---|---|---|
| VPC | 缩放、裁剪和组合变换 | NV12 → NV12 |
| VENC | H.264/H.265 硬件编码 | NV12 → 视频码流 |
| VDEC | H.264/H.265 硬件解码 | 视频码流 → NV12 |
| JPEG | JPEG硬件编解码 | NV12 ↔ JPEG |


<!--
先让学生区分 AI Core 和媒体处理单元。DVPP 的通过不能直接证明模型推理通过，模型推理通过也不能替代媒体链路验证。
-->

---

## PyACL是应用进入DVPP的边界

<div class="split"><figure><img src="../book/img6/cann_acl_dvpp_stack.png" alt="Python、ACL Runtime、DVPP Driver 与 Ascend 310B 硬件层次图"><figcaption>Python应用通过acl.media与acl.rt调用ACL Runtime，再由DVPP驱动访问硬件。</figcaption></figure><div><ul><li>应用层调用 <code>acl.media</code> 和 <code>acl.rt</code>。</li><li>ACL Runtime负责设备、上下文、通道和内存接口。</li><li>VENC、VDEC、VPC与JPEG走各自的DVPP路径。</li><li>媒体模块的调用结果要单独记录。</li></ul></div></div>


<!--
带学生从应用层向下定位。Python 报错可能来自导入、Runtime、驱动或某个媒体模块，不能一律归因于硬件故障。
-->

---

<!-- _class: center -->

## 编程模型：显式通道加异步回调

1. 初始化ACL，设置Device、Context和Stream。
2. 创建对应模块的通道描述符与通道。
3. 准备符合格式和stride要求的设备内存。
4. 提交异步任务，在回调线程接收结果。
5. 按通道、描述符、内存和ACL的顺序释放资源；回调线程必须绑定正确的ACL上下文。


<!--
强调“创建通道”和“提交任务”是不同阶段。507018 发生在通道创建阶段，不应该被描述成编码质量或推理精度问题。
-->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**NV12 与视频编解码**" -->

<!-- _class: center -->

## NV12的宽度、stride和缓冲区大小

| 检查项 | 规则 | 失败风险 |
|---|---|---|
| 像素格式 | 常用NV12，Y平面后接交错UV | 格式不符导致拒绝或颜色异常 |
| 宽度stride | 通常按16对齐 | 按紧凑宽度分配会造成越界或花屏 |
| 高度stride | 按2对齐 | 输出/输入描述不一致 |
| 缓冲区大小 | `stride_w × stride_h × 3 / 2` | 小算一段就可能踩坏内存 |
| 数据搬运 | Host/Device 方向与同步必须匹配 | 提前释放或读取未完成结果 |


<!--
用 640 宽举例：640 已经 16 对齐；638 要补到 640。NV12 还必须考虑 UV 平面，因此不能只分配 width×height。
-->

---

<!-- _class: visual -->

## VENC的输入是受约束的NV12

![VENC从NV12输入到H.264码流的处理流程](../book/img6/venc_encode_flow.png)

编码链路包含格式准备、通道提交和回调取流；回调成功后才得到可读取的码流。


<!--
先指出哪一步接收原始图像，再指出哪一步通知应用读取码流。
-->

---

<!-- _class: center -->

## VENC参数决定能否建立合法通道

| 参数 | 课堂检查点 | 常见错误 |
|---|---|---|
| `entype` | H.264与H.265使用不同编码类型 | codec名称和entype混用 |
| 宽高与stride | 输入尺寸和内存布局一致 | 只改宽高，没有重算缓冲区 |
| 码率 | `max_bit_rate` 使用kbps | 把bps当成kbps |
| GOP | 关键帧间隔必须在有效范围 | GOP为0 |
| 像素格式 | 输入为NV12 | 把 BGR/JPG 直接送入VENC |


<!--
逐项对照代码中的 create_venc_channel。码率单位、GOP、NV12 和 stride 是最容易在通道创建前就出错的四个对象。
-->

---

<!-- _class: center -->

## NV12实际需要多少内存？

<div class="split lesson"><div><h3>有效画面</h3><p>宽640、高480，亮度平面每像素1字节。</p><p>紧密排列时共460,800字节。</p></div><div><h3>带行填充</h3><p>假设每行占672字节，高度仍为480。</p><p>总量为672 × 480 × 1.5，即483,840字节。</p></div></div>

> 如果仍按画面宽度分配，缓冲区少了多少字节？


<!--
少 23,040 字节。672 是课堂假设，真实值应从图像描述中读取。
-->

---

<!-- _class: center -->

## 创建编码通道失败，先查什么？

<div class="split lesson"><div><h3>读返回位置</h3><p>若创建通道就返回错误，先核对编码格式、分辨率和通道属性。</p></div><div><h3>缩小范围</h3><p>用相同参数和单通道样例复现。</p><p>创建成功后，再检查提交帧和回调是否完成。</p></div></div>

> 还没提交第一帧，能把错误归因于视频画面内容吗？


<!--
引导学生在程序里标出创建、提交和回调三个位置，按先后顺序读第一处错误。
-->

---

<!-- _class: visual -->

## VDEC走反向链路并回调NV12

![VDEC从H.264码流到NV12帧的通道模型](../book/img6/vdec_channel_model.png)

解码器接收压缩码流，应用在回调中取得解码后的图像。


<!--
不要把 VENC 和 VDEC 写成同一个通道。它们方向相反，回调参数顺序、码流描述和清理顺序都不同。
-->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**图像缩放与 JPEG 编解码**" -->


<!-- _class: section -->

# 02

## VPC、JPEG与媒体链路

---

<!-- _class: center -->

## VPC缩放到一半，图像字节数会减半吗？

<div class="split lesson"><div><h3>输入NV12</h3><p>假设宽、高与行跨度都按有效尺寸计。</p><p>640 × 480 × 1.5 = 460,800字节。</p></div><div><h3>输出NV12</h3><p>宽和高各减半。</p><p>320 × 240 × 1.5 = 115,200字节。</p></div></div>

> 为什么像素数变为四分之一？若行末还有填充，该用什么值计算？


<!--
用图像描述中的实际行跨度和高度跨度估算缓冲区。核对输出的有效区域与填充区域。
-->

---

<!-- _class: center -->

## JPEG编解码让NV12与压缩帧往返转换

1. JPEGE读取NV12，预测输出缓冲，提交异步编码。
2. 同步或回调完成后，读取实际JPEG大小。
3. JPEGD读取JPEG头，获得宽高与格式。
4. 预测解码大小，输出NV12。
5. 核对编码和解码的尺寸、内容与资源释放；JPEG结果不能替代VENC记录。


<!--
JPEGE 的输出是 JPEG 字节，不是 stream_desc；JPEGD 则从 JPEG 信息推导输出 NV12 大小。两者共用 NV12，但 API 要求不同，也没有 VENC 视频编码的语义。
-->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**WebRTC 视频传输**" -->

<!-- _class: center -->

## 浏览器怎样收到开发板的视频？

<div class="split lesson"><div><h3>协商连接</h3><p>浏览器与服务端交换会话信息。</p><p>检查连接状态，区分页面加载和媒体连接。</p></div><div><h3>传输媒体</h3><p>采集图像后完成格式转换和编码。</p><p>浏览器接收媒体包，解码并显示视频帧。</p></div></div>

> 页面能打开却一直黑屏，先看连接状态还是模型结果？


<!--
先确认媒体连接和帧计数，再向上游查编码和采集。
-->

---

<!-- _class: screenshot -->

## 8T板载WebRTC前端布局

<img src="screenshots/book/chapter6-webrtc-demo-book.png" alt="8T 开发板 HTTP 服务加载的 WebRTC 接收页，状态显示 HTTP 服务不可用、PeerConnection 未建立" style="max-height:365px">

**结论范围：仅证明板载前端布局，不证明信令/媒体/VENC。**


<!--
截图来自 8T 的静态 HTTP 页面。画面中的 HTTP 服务“不可用”和 PeerConnection“未建立”必须保留，不能用页面存在推导 aiortc、RTP、媒体接收或 VENC 成功。
-->

---

## 最小复现命令

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python samples/chapter6/check_cann.py
python samples/chapter6/vpc/vpc_minimal.py
python samples/chapter6/venc/venc_minimal.py
python samples/chapter6/vdec/vdec_minimal.py
python samples/chapter6/jpeg/jpeg_minimal.py
```

命令必须在板端CANN环境中运行。`venc_minimal.py` 当前应在通道创建处失败，并保留失败日志。


<!--
先运行 check_cann，再按 VPC、VENC、VDEC、JPEG 顺序验证。VENC 失败时不要删除日志，也不要把后续 WebRTC 启动当作 VENC 恢复。
-->

---

## 请求1080p60，为什么画面只有约15帧/秒？

相机输出MJPEG。要持续处理每秒60帧，每个串行处理阶段平均只有约 **16.7 ms**。

| 处理路径 | 历史样例中的耗时 | 视频轨帧率 |
|---|---|---|
| CPU解码与软件编码 | JPEG解码约20～32 ms | 约15帧/秒 |
| JPEGD与H.264硬编 | 解码约4.9～9.5 ms，编码约6.3～6.5 ms | 约60帧/秒 |

若仍用CPU解码，单是解码就超过帧间隔。只换编码器不能消除前面的积压。

<!-- 这是教材的历史 1080p 测量，视频轨帧率与浏览器实际显示帧率分开读。 -->

---

## 从摄像头到浏览器，怎样找到掉帧的位置？

在同一段10秒窗口内计数。假设摄像头收到600帧，编码器输出590帧，浏览器解码430帧。

<div class="split lesson"><div><h3>先算各段差值</h3><p>采集到编码相差10帧，编码到浏览器解码相差160帧。</p></div><div><h3>再缩小范围</h3><p>查看发送队列、网络丢包与接收端解码统计，核对各段的帧时间戳。</p></div></div>

> 队列里还有未送出的帧时，为什么不能把差值直接算成丢包数？

<!-- 区分排队、传输、解码与主动丢帧。课堂计数只是定位起点。 -->

---

<!-- header: "第6章：DVPP图像与视频处理　›　**媒体链路排障**" -->

<!-- _class: center -->

## 媒体故障按层排查

1. `import acl` 失败：先查Python、CANN环境变量与架构。
2. Device不可见：查驱动、设备节点、权限和 `npu-smi`。
3. 通道创建失败：查格式、stride、尺寸、码率、GOP和驱动日志。
4. 回调无结果：查回调线程的ACL Context、完成条件和队列。
5. 画面异常：查NV12平面、stride、裁剪坐标和颜色转换路径。


<!--
507018 先停在通道创建层。不要因为日志里出现 venc 就继续分析 H.264 码流，因为通道还没有建立。
-->

---

<!-- _class: center -->

## 练习：画面偏色和画面撕裂分别怎么查？

<div class="split lesson"><div><h3>先查颜色</h3><p>使用已知色块作为输入，核对UV顺序。</p><p>比较转换前后的同一位置。</p></div><div><h3>再查布局</h3><p>核对有效宽度、行跨度和缓冲区大小。</p><p>检查回调完成前是否复用了内存。</p></div></div>

> 怎样只改变一个条件，验证自己的判断？


<!--
让学生写下输入、改动项和预期变化。画面现象只能提示排查方向。
-->
