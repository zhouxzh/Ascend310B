---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "案例 3：智能电子琴"
---

<!-- _class: cover -->

# 案例 3：智能电子琴

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 神经网络控制量，CPU 合成声音



<!--
本案例把实时演奏、MIDI文件渲染和麦克风音色转换分成三条链。神经网络只预测控制量，波形合成与设备路由在CPU侧完成。
-->

---

<!-- header: "案例 3：智能电子琴　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 分清实时演奏、MIDI 渲染与音色转换
- 理解神经网络控制量与 CPU 合成分工
- 核对三套模型与转换路径
- 按四层证据验收界面、模型与音频

> 为什么按键需要逐帧计算，渲染 MIDI 却要先读完整首曲子？


<!--
让学生分别说出按键、文件和麦克风三种输入。
-->

---

<!-- header: "案例 3：智能电子琴　›　**音符合成与 DDSP**" -->

<!-- _class: section -->

# 01

## 从音符到波形

---

<!-- _class: center -->

## 一个工作台，三种时间尺度

| 任务 | 输入 | 模型输出 | 产物 |
|---|---|---|---|
| 实时演奏 | 电脑键盘、触摸屏或 MIDI | Piano-DDSP控制量 | 实时声音 |
| MIDI渲染 | MIDI文件 | Expression与Synthesis控制 | WAV与版本 |
| 音色转换 | 实体麦克风 | Feature与Control控制量 | 实时单音音色 |

设备页只查看和测试资源，不参与音乐生成。三条链共享NPU与音频设备，但状态和验收协议不同。


<!--
先让学生建立三种任务模型。实时演奏关注毫秒级反馈，文件渲染关注整曲上下文，DDSP-VST关注实体音频双工链路。
-->

---

<!-- _class: visual -->

## DDSP 怎样合成声音

<img src="../experiment/img3/ddsp-synthesis-flow-textbook.png" alt="DDSP 怎样合成声音" style="max-height:430px;max-width:100%;object-fit:contain">

网络逐帧预测幅度、谐波和噪声，CPU 在音频采样率下合成波形。


<!--
沿图分辨网络输出的控制量与最后合成的波形。
-->

---

## 一个谐波在相邻采样之间走过多少相位？

设采样率为 16 000 Hz，基频为 400 Hz。一个基频周期有 40 个采样点。

| 分量 | 频率 | 每个采样间隔的相位增量 |
|---|---:|---:|
| 基频 | 400 Hz | 360° ÷ 40 = 9° |
| 第二谐波 | 800 Hz | 18° |
| 第三谐波 | 1200 Hz | 27° |

合成器逐点累加相位，再按各分量的幅度叠加波形。跨帧保留相位能减少波形突跳。

<!-- 引导学生写出第 k 个谐波每步增加 360° × k × 基频 ÷ 采样率。 -->

---

## 音高升高，能保留的谐波为什么变少？

继续用 16 kHz 采样。只保留频率低于 8 kHz 的谐波。

<div class="split lesson"><div><h3>基频 400 Hz</h3><p>第 19 次谐波为 7600 Hz。第 20 次已到上限，保留前 19 次。</p></div><div><h3>基频 800 Hz</h3><p>第 9 次谐波为 7200 Hz。第 10 次已到上限，只能保留前 9 次。</p></div></div>

> 若把 8800 Hz 的分量直接采样，它会混叠到哪个频率？

<!-- 折回到 7200 Hz。说明音高改变时为何还要调整可合成的频谱范围。 -->

---

<!-- header: "案例 3：智能电子琴　›　**三种音色模型**" -->

<!-- _class: visual -->

## Piano-DDSP 怎样同时演奏多个音符

<img src="../experiment/img3/piano-ddsp-architecture-textbook.png" alt="Piano-DDSP 怎样同时演奏多个音符" style="max-height:430px;max-width:100%;object-fit:contain">

每个声部保留自己的循环状态。松开琴键后，声音还会继续衰减。


<!--
请学生找出按键事件如何进入钢琴控制网络。
-->

---

<!-- _class: visual -->

## MIDI-DDSP 怎样为乐谱加上表情

<img src="../experiment/img3/midi-ddsp-architecture-textbook.png" alt="MIDI-DDSP 怎样为乐谱加上表情" style="max-height:430px;max-width:100%;object-fit:contain">

先利用整曲上下文预测演奏表情，再逐声部合成并混音。


<!--
按声部追踪从音符事件到整段渲染的过程。
-->

---

<!-- _class: visual -->

## DDSP-VST 怎样保留音高并改变音色

<img src="../experiment/img3/ddsp-vst-architecture-textbook.png" alt="DDSP-VST 怎样保留音高并改变音色" style="max-height:430px;max-width:100%;object-fit:contain">

Feature 提取音高等特征，Control 结合上一帧状态预测目标音色。


<!--
对照麦克风输入与合成输出，找出控制音高和响度的位置。
-->

---

<!-- _class: center -->

## 三套模型不能互换

| 维度 | Piano-DDSP | MIDI-DDSP | DDSP-VST |
|---|---|---|---|
| 用途 | 实时复音钢琴 | 离线整曲渲染 | 单音音色转换 |
| 复音 | 16声部 | 分声部后混音 | 单音 |
| 控制率 | 250Hz | 250Hz | 50Hz |
| 上下文 | 当前与历史状态 | 整曲双向上下文 | 滑动窗口与GRU状态 |
| DSP | CPU谐波噪声与混响 | CPU合成与stem混音 | CPU合成、增益与混响 |

模型名称相近，不表示输入、状态或输出格式可以互相替代。


<!--
重点比较时间模型与上下文。MIDI-DDSP需要完整前后文，不能直接塞入4ms实时按键路径；DDSP-VST只处理单音输入。
-->

---

<!-- _class: center -->

## 模型来源与转换路径

| 模型族 | 上游来源 | ONNX形成 | 板端产物 |
|---|---|---|---|
| Piano-DDSP | PyTorch训练checkpoint | 展开循环状态并导出ONNX | Piano OM bundle |
| MIDI-DDSP | 上游TFLite | 重构8类stateful组件 | 版本化OM包 |
| DDSP-VST | 上游TFLite | Feature与Control分别流式化 | Feature OM与11个Control OM |

三套网络先导出 ONNX，在板端转换成对应算力的 OM，再逐帧核对输出。


<!--
上游来源决定迁移方法。把循环状态显式化，并在连续多帧上对齐输出，是两类TFLite模型进入ONNX和OM前的关键。
-->

---

<!-- header: "案例 3：智能电子琴　›　**模型转换与推理耗时**" -->

<!-- _class: section -->

# 02

## 模型转换误差与双板耗时

---

<!-- _class: center -->

## 小提琴音色的转换误差

8T 上用相同输入逐帧运行 Control，各自回传 GRU 状态。以 ONNX Runtime FP32 为参考，比较归一化均方根误差。

| 输出 | FP16 | 混合精度 |
|---|---:|---:|
| 幅度 | 0.1803% | 0.0646% |
| 有效谐波幅度 | 0.2326% | 0.0880% |
| 噪声系数 | 0.3515% | 0.1916% |
| GRU 状态 | 0.1840% | 0.0880% |

数值更接近参考输出后，还要在相同音量下试听。


<!--
先核对比较对象，再请学生解释误差大小与主观听感的区别。
-->

---

<!-- _class: center -->

## 相同输入下的两块开发板

| 任务 | 8T | 20T |
|---|---:|---:|
| 钢琴单帧 P95 | 1.060 ms | 0.882 ms |
| MIDI 整曲渲染 | 16.339 s | 16.015 s |
| 变声双模型同帧 P95 | 11.137 ms | 5.976 ms |

- 钢琴按 C4，预热 30 帧，计时 1,000 帧。
- 同一首 30 音符的曲子，两板都生成了 12.936 秒的 WAV。
- 输入 440 Hz 数字单音，预热 30 帧，计时 300 帧。变声控制周期为 20 ms。


<!--
先确认输入相同，再分别读出两块板的结果。
-->

---

<!-- _class: visual -->

## 钢琴控制网络的单次执行耗时

<img src="../experiment/img3/piano-performance.png" alt="钢琴控制网络的单次执行耗时" style="max-height:430px;max-width:100%;object-fit:contain">

固定零输入，预热 10 次，计时 150 次。这里不含音频合成和播放缓冲。


<!--
找出一次模型调用之外仍会增加延迟的环节。
-->

---

<!-- header: "案例 3：智能电子琴　›　**实时变声与整曲渲染**" -->

<!-- _class: visual -->

## 切换音色会让变声跟不上吗

<img src="../experiment/img3/vst-performance.png" alt="切换音色会让变声跟不上吗" style="max-height:430px;max-width:100%;object-fit:contain">

两板的 Control 耗时 P95 都低于 0.5 ms。还要为 Feature 和音频处理留出时间。


<!--
询问切换音色时会改变哪条模型路径。
-->

---

<!-- _class: visual -->

## 渲染整首曲子，时间花在哪里

<img src="../experiment/img3/midi-performance.png" alt="渲染整首曲子，时间花在哪里" style="max-height:402px;max-width:100%;object-fit:contain">

分母为八个组件的累计推理时间。20T 的音色预测只调用一次，就用了约 4.05 秒。


<!--
用调用次数乘单次耗时，对照只执行一次的长序列任务。
-->

---

<!-- _class: visual -->

## 用 msprof 分开看执行与等待

<img src="../experiment/img3/timbre-performance.png" alt="用 msprof 分开看执行与等待" style="max-height:430px;max-width:100%;object-fit:contain">

固定零输入下采集 5 次迭代。20T 音色预测的任务间等待累计约 1.69 秒。


<!--
从时间线找到最长的一段，核对它对应的网络。
-->

---

<!-- header: "案例 3：智能电子琴　›　**工作台架构与设备共享**" -->

<!-- _class: section -->

# 03

## 程序架构与设备共享

---

<!-- _class: visual -->

## 开发电脑与板端的职责边界

![案例3开发电脑与Ascend 310B开发板边界](../experiment/img3/runtime-boundary-textbook.png)


<!--
左侧负责源码、固定revision、ONNX检查与前端构建；右侧负责ATC、OM、PyACL、音频和FastAPI。不要把CANN或实体音频操作搬到开发电脑。
-->

---

<!-- _class: center -->

## 麦克风测试为什么会占用演奏资源？

<div class="split lesson"><div><h3>开始一项任务</h3><p>实时钢琴、麦克风效果和播放任务都需要音频设备。</p><p>已有任务运行时，先检查占用提示。</p></div><div><h3>切换任务</h3><p>停止当前任务，等待模型和音频设备释放。</p><p>重新选择输入、输出设备，再开始下一项。</p></div></div>

> 刚结束试奏，下一项测试却提示设备忙，应先看哪里？


<!--
检查后端任务状态与资源锁，再检查设备占用。避免重复点击启动。
-->

---

<!-- _class: center -->

## FastAPI 用三种通信承载不同状态

| 通信 | 用途 | 约束 |
|---|---|---|
| REST查询 | 模型、设备和状态快照 | 可重复读取，不改资源 |
| REST命令 | 启停、渲染和设备测试 | 有副作用，需校验资源 |
| WebSocket | 音符、进度、设备与指标 | 短暂事件，不能靠轮询补 |
| 文件访问 | MIDI、WAV、录音和报告 | 与实时控制消息分离 |

客户端提交目录ID与有界参数，服务端负责真实模型和设备解析。


<!--
状态快照与事件流配合使用。断线恢复先读快照，再接续事件；浏览器永远不提交任意文件路径或设备命令。
-->

---

<!-- _class: center -->

## 两个钢琴卷帘采用不同时间模型

| 卷帘 | 时间来源 | 绘制策略 | 边界 |
|---|---|---|---|
| 实时卷帘 | WebSocket音符边沿 | 缓存网格，仅更新轨迹 | 限制历史长度，空闲停画 |
| 文件卷帘 | 完整MIDI时间轴 | 静态网格、音符层、光标层 | 只读，不是MIDI编辑器 |
| 短音可见性 | 真实note edge | 保留最小可见高度 | 快按快放不丢失 |
| 长曲目 | 解析后的音符数据 | 分层Canvas，避免逐音符DOM | 控制缩放与重绘成本 |

放大后开启自动跟随，曲中光标稳定在视窗约 30% 处。暂停、跳转和循环后再核对声音。


<!--
实时卷帘服务于现场反馈，文件卷帘服务于整曲定位。引擎和状态必须分开，否则刷新或回放会造成错误轨迹。
-->

---

<!-- header: "案例 3：智能电子琴　›　**工作台部署**" -->

<!-- _class: section -->

# 04

## 搭建工作台与试奏

---

<!-- _class: center -->

## 开发板准备模型与曲目

首次克隆教材到 ~/Ascend310B。先进入 samples/case3，确认两端 Git 提交一致。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -m pip install -r requirements.txt
```


<!--
完成环境准备后，保持当前终端和工作目录。
-->

---

## 下载并校验模型与曲目

继续在开发板的 `samples/case3` 目录中执行。

```bash
python scripts/download_models.py
python scripts/download_models.py --check
python scripts/download_datasets.py
python scripts/download_datasets.py --check
```

脚本按芯片选择 8T 或 20T 文件，检查大小和 SHA-256。


<!--
让学生分别指认模型和数据集的下载命令及对应的离线检查命令。
-->

---

<!-- _class: center -->

## 从电脑同步前端，再到开发板启动

在电脑的 samples/case3 下执行，将 ascend8t 换成目标板的 SSH 别名。

```powershell
python tools/deploy_webui.py ascend8t
```

先停止旧服务。脚本在电脑上构建页面，传到板端校验后切换。回到刚才的板端终端执行

```bash
python scripts/check_webui_env.py
python scripts/run_webui.py
```

电脑浏览器打开启动日志中的局域网地址，端口为 8765。


<!--
先区分电脑端的构建和板端的启动命令。
-->

---

<!-- _class: center -->

## 设备选择必须具体到输入与输出

- 触摸屏只提供13或25键屏幕琴键。
- 实体MIDI键盘提供32/49/61/88键视图，输入来自板端端口。
- DDSP-VST只接受实体PulseAudio capture，不接受monitor。
- 设备丢失时明确停止，不静默切换到另一台设备。
- 蓝牙延迟属于音频链路，不能归因于NPU推理。


<!--
设备路径必须显式。尤其PulseAudio monitor只是回放监视，不是麦克风；自动改路会破坏实验归因。
-->

---

<!-- header: "案例 3：智能电子琴　›　**键盘与触屏演奏**" -->

<!-- _class: screenshot -->

## 8T 上的实时演奏工作台

![8T 上的智能电子琴实时演奏页面](screenshots/cases/case3-performance-main-1920x1080.png)

在实时演奏工作区选择输入方式和音色，开始演奏后可在卷帘上查看音符。


<!--
先找输入方式和音色选择，再看卷帘区域。没有按键事件时卷帘应当为空。
-->

---

<!-- _class: visual -->

## 电脑键盘与浏览器出声

<img src="../experiment/img3/ui-computer-keyboard.png" alt="电脑键盘与浏览器出声" style="max-height:430px;max-width:100%;object-fit:contain">

选择「电脑键盘」和「当前浏览器」，点「开始演奏」。按 Z 弹出 C4。


<!--
确认浏览器获得键盘焦点，并指出播放声音的是哪台设备。
-->

---

<!-- _class: center -->

## 两排键怎样接上一个八度

| 音域 | 白键 | 黑键 |
|---|---|---|
| C4 至 B4 | Z X C V B N M | S D G H J |
| C5 至 C6 | Q W E R T Y U I | 2 3 5 6 7 |

1. 连按 `M , . /`，听 B4、C5、D5、E5。
2. 按住逗号再按 Q，两键共用 C5，最后一个键松开才停音。
3. 方向键左右移八度，空格延音。试奏后点「停止」。


<!--
沿两排按键找出相邻音区的衔接位置。
-->

---

<!-- _class: visual -->

## 实时演奏：触摸屏模式

<img src="screenshots/cases/historical/case3-touch-performance-redacted.png" alt="实时演奏触摸屏模式" style="max-height:430px">

点按屏幕琴键，实时卷帘显示演奏音符。


<!--
观察一次按下与松开怎样改变卷帘上的音符长度。
-->

---

<!-- _class: visual -->

## 实时演奏：实体MIDI模式

<img src="screenshots/cases/historical/case3-midi-keyboard-redacted.png" alt="实时演奏实体MIDI模式" style="max-height:430px">

选择实体 MIDI 输入端口，查看实时演奏卷帘。


<!--
先检查 MIDI 端口，再观察实体按键能否触发页面事件。
-->

---

<!-- _class: center -->

## 从状态检查到一次触控发声

1. 服务启动后打开演奏页面。在板端检查`http://127.0.0.1:8765/api/v1/status`，确认会话及实体音频输出已选定。
2. 调低输出音量，触屏按一个键。观察卷帘是否出现并结束一次音符事件。
3. 确认所选扬声器有声音，记录非静音PCM、欠载与削波。无声时先核对输出设备、静音和会话。


<!--
一次单音只验证触控、会话和发声链路。实体MIDI、整曲渲染和DDSP-VST双工需各自验证。
-->

---

<!-- header: "案例 3：智能电子琴　›　**曲目渲染与实时变声**" -->

<!-- _class: visual -->

## MIDI-DDSP：新建整曲渲染

<img src="screenshots/cases/historical/case3-midi-ddsp-render-redacted.png" alt="MIDI-DDSP新建渲染" style="max-height:430px">

在「新建渲染」选择 ddsp-test.mid，核对声部和音色，点「开始渲染」。


<!--
请学生依次定位声部选择、乐器分配和渲染入口。
-->

---

<!-- _class: visual -->

## MIDI-DDSP：音频库

<img src="screenshots/cases/historical/case3-midi-ddsp-library-redacted.png" alt="MIDI-DDSP音频库" style="max-height:430px">

选中刚渲染的版本，将「播放位置」设为「当前浏览器」，点「浏览器播放」。


<!--
选择同一输入的两个渲染版本，核对当前卷帘与播放对象。
-->

---

<!-- _class: visual -->

## DDSP-VST：实时音色控制

<img src="screenshots/cases/historical/case3-vst-tone-redacted.png" alt="DDSP-VST音色控制" style="max-height:430px">

停止钢琴会话，选择板端 USB 麦克风、音色和「当前浏览器」，点「启动」。


<!--
分清音高、响度和音色三个控制量，每次只改变一项。
-->

---

<!-- _class: visual -->

## DDSP-VST：输入门与安全状态

<img src="screenshots/cases/historical/case3-vst-gate-redacted.png" alt="DDSP-VST输入门" style="max-height:430px">

安静等待校准，再用独立声源播放持续单音。听完点「停止」。


<!--
沿输入电平变化解释开启阈值和迟滞如何避免频繁开关。
-->

---

## 模型赶上了每帧的期限，为什么还听到回声？

假设每块音频覆盖 20 ms。采集端积压 3 块，播放端还排着 4 块，模型与合成共耗时 15 ms。

**估算等待与计算耗时 = (3 + 4) × 20 + 15 = 155 ms**

- 先分别记录采集、推理结束和播放时刻，找到最长的一段。
- 每次只缩短一端缓冲，观察是否出现采集溢出或播放欠载。

> 如果只把计算时间减半，排队时间会自动减半吗？

<!-- 这是固定队列深度的算例。缩短缓冲时注意音频连续性与延迟的取舍。 -->

---

<!-- header: "案例 3：智能电子琴　›　**功能验证与排障**" -->

<!-- _class: section -->

# 05

## 功能检查与课堂练习

---

<!-- _class: center -->

## 界面、模型和音频分别验收

| 证据层 | 需要证明 |
|---|---|
| 前端 | 布局、控件状态、卷帘与错误提示 |
| API/WebSocket | 请求参数、事件顺序和资源锁 |
| 模型 | 连续状态数值、OM加载与输入输出 |
| 音频 | 非静音PCM、设备路由、欠载、削波和听感 |

先看按键事件，再看音频输出和实际听感，找出最先没有响应的一步。


<!--
四个证据层不能互相替代。尤其HTTP 200或页面动画不能证明OM推理和实体音频输出。
-->

---

<!-- _class: center -->

## 用 ChatGPT 或 DSH 排查无声问题

1. 比较两端的 `git rev-parse HEAD`，确认程序版本。
2. 在板端检查模型和环境，找出第一条错误。
3. 服务启动后，查询工作台状态。

```bash
curl -fsS http://127.0.0.1:8765/api/v1/status
```

把输出交给 ChatGPT，或在案例目录用 DSH 查看。请它区分键盘输入、会话状态和播放位置，逐项给出验证方法。最后按键试听。


<!--
让学生指出状态接口能检查的部分，以及需要现场听辨的部分。
-->

---

<!-- _class: center -->

## 按键亮了却没有声音，怎样缩小范围？

<div class="split lesson"><div><h3>先看输入</h3><p>确认页面收到按下和松开事件。</p><p>核对当前演奏模式和 MIDI 输入设备。</p></div><div><h3>再看输出</h3><p>区分浏览器播放与开发板输出。</p><p>核对所选设备，观察是否生成了非静音音频。</p></div></div>

> 如果界面没有收到按键事件，第一项检查应该放在哪一端？


<!--
从键盘输入和网页焦点开始。使用课堂测试素材，避免采集或展示个人录音。
-->

---

<!-- _class: center -->

## 课堂练习：卷帘里有音符，为什么没有声音？

<div class="split lesson"><div><h3>从输入往后查</h3><p>观察一次按下与松开，核对卷帘上的音符和时长。</p><p>再看当前任务和模型输出。</p></div><div><h3>从播放端往回查</h3><p>确认声音应从电脑还是开发板输出。</p><p>核对设备、静音状态和音频数据。</p></div></div>

> 若合成结果里有非零采样，下一步怎样区分设备选择与播放故障？


<!--
让一组从按键向后追踪，另一组从输出端反查，比较两组找到的异常位置。
-->
