---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "案例 3：智能电子琴"
---

<!-- _class: cover -->

# 案例 3：智能电子琴

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 神经网络控制量，CPU 合成声音


<div class="source">依据：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html">src/experiment/case3.md</a>；实现：<a href="https://github.com/zhouxzh/Ascend310B/blob/main/samples/case3/README.md"><code>samples/case3</code></a></div>

<!--
本案例把实时演奏、MIDI文件渲染和麦克风音色转换分成三条链。神经网络只预测控制量，波形合成与设备路由在CPU侧完成。
-->

---

<!-- _class: center -->

## 本讲目标与路线

- 分清实时演奏、MIDI 渲染与音色转换
- 理解神经网络控制量与 CPU 合成分工
- 核对三套模型与转换路径
- 按四层证据验收界面、模型与音频

> 为什么按键需要逐帧计算，渲染 MIDI 却要先读完整首曲子？

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html"><code>src/experiment/case3.md</code></a></div>

<!--

-->

---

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

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-capabilities"><code>src/experiment/case3.md</code>「系统功能」</a></div>

<!--
先让学生建立三种任务模型。实时演奏关注毫秒级反馈，文件渲染关注整曲上下文，DDSP-VST关注实体音频双工链路。
-->

---

<!-- _class: visual -->

## DDSP 怎样合成声音

<img src="../experiment/img3/case3-ddsp-synthesis-flow-textbook.png" alt="DDSP 怎样合成声音" style="max-height:430px;max-width:100%;object-fit:contain">

网络逐帧预测幅度、谐波和噪声，CPU 在音频采样率下合成波形。

---

<!-- _class: visual -->

## Piano-DDSP 怎样同时演奏多个音符

<img src="../experiment/img3/case3-piano-ddsp-architecture-textbook.png" alt="Piano-DDSP 怎样同时演奏多个音符" style="max-height:430px;max-width:100%;object-fit:contain">

每个声部保留自己的循环状态。松开琴键后，声音还会继续衰减。

---

<!-- _class: visual -->

## MIDI-DDSP 怎样为乐谱加上表情

<img src="../experiment/img3/case3-midi-ddsp-architecture-textbook.png" alt="MIDI-DDSP 怎样为乐谱加上表情" style="max-height:430px;max-width:100%;object-fit:contain">

先利用整曲上下文预测演奏表情，再逐声部合成并混音。

---

<!-- _class: visual -->

## DDSP-VST 怎样保留音高并改变音色

<img src="../experiment/img3/case3-ddsp-vst-architecture-textbook.png" alt="DDSP-VST 怎样保留音高并改变音色" style="max-height:430px;max-width:100%;object-fit:contain">

Feature 提取音高等特征，Control 结合上一帧状态预测目标音色。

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

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-model-comparison"><code>src/experiment/case3.md</code>「三套网络对比」</a></div>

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

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-model-deployment"><code>src/experiment/case3.md</code></a></div>

<!--
上游来源决定迁移方法。把循环状态显式化，并在连续多帧上对齐输出，是两类TFLite模型进入ONNX和OM前的关键。
-->

---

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

---

<!-- _class: visual -->

## 钢琴控制网络的单次执行耗时

<img src="../experiment/img3/case3-piano-performance.png" alt="钢琴控制网络的单次执行耗时" style="max-height:430px;max-width:100%;object-fit:contain">

固定零输入，预热 10 次，计时 150 次。这里不含音频合成和播放缓冲。

---

<!-- _class: visual -->

## 切换音色会让变声跟不上吗

<img src="../experiment/img3/case3-vst-performance.png" alt="切换音色会让变声跟不上吗" style="max-height:430px;max-width:100%;object-fit:contain">

两板的 Control 耗时 P95 都低于 0.5 ms。还要为 Feature 和音频处理留出时间。

---

<!-- _class: visual -->

## 渲染整首曲子，时间花在哪里

<img src="../experiment/img3/case3-midi-performance.png" alt="渲染整首曲子，时间花在哪里" style="max-height:430px;max-width:100%;object-fit:contain">

分母为八个组件的累计推理时间。20T 的音色预测只调用一次，就用了约 4.05 秒。

---

<!-- _class: visual -->

## 用 msprof 分开看执行与等待

<img src="../experiment/img3/case3-timbre-performance.png" alt="用 msprof 分开看执行与等待" style="max-height:430px;max-width:100%;object-fit:contain">

固定零输入下采集 5 次迭代。20T 音色预测的任务间等待累计约 1.69 秒。

---

<!-- _class: section -->

# 03

## 程序架构与设备共享

---

<!-- _class: visual -->

## 开发电脑与板端的职责边界

![案例3开发电脑与Ascend 310B开发板边界](../experiment/img3/case3-runtime-boundary-textbook.png)

<div class="source">图片：<a href="https://github.com/zhouxzh/Ascend310B/blob/main/src/experiment/img3/case3-runtime-boundary.png"><code>src/experiment/img3/case3-runtime-boundary.png</code></a>；出处：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-runtime-boundary"><code>src/experiment/case3.md</code>「开发电脑与开发板的职责边界」</a></div>

<!--
左侧负责源码、固定revision、ONNX检查与前端构建；右侧负责ATC、OM、PyACL、音频和FastAPI。不要把CANN或实体音频操作搬到开发电脑。
-->

---

<!-- _class: center -->

## 后端用资源互斥保护硬件

- 实时钢琴与VST Effect共享同一资源锁。
- MIDI-DDSP播放、麦克风测试和扬声器测试也需独占。
- 冲突请求明确拒绝，不自动切换设备或推理后端。
- 停止、异常和设备断开都释放模型、音频与MIDI资源。
- 浏览器只提交目录ID和有界参数，服务端解析真实路径。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-resource-coordinator"><code>src/experiment/case3.md</code>.2、§7.4</a></div>

<!--
资源锁不是性能优化，而是正确性条件。多个任务同时打开OM或音频设备会产生无法归因的状态。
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

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-api"><code>src/experiment/case3.md</code>.4</a></div>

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

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-canvas"><code>src/experiment/case3.md</code>.2</a></div>

<!--
实时卷帘服务于现场反馈，文件卷帘服务于整曲定位。引擎和状态必须分开，否则刷新或回放会造成错误轨迹。
-->

---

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
python scripts/download_models.py
python scripts/download_models.py --check
python scripts/download_datasets.py
python scripts/download_datasets.py --check
```

脚本按芯片选择 8T 或 20T 文件，检查大小和 SHA-256。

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

---

<!-- _class: center -->

## 设备选择必须具体到输入与输出

- 触摸屏只提供13或25键屏幕琴键。
- 实体MIDI键盘提供32/49/61/88键视图，输入来自板端端口。
- DDSP-VST只接受实体PulseAudio capture，不接受monitor。
- 设备丢失时明确停止，不静默切换到另一台设备。
- 蓝牙延迟属于音频链路，不能归因于NPU推理。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-ui-midi-keyboard"><code>src/experiment/case3.md</code>.2、§9.10</a></div>

<!--
设备路径必须显式。尤其PulseAudio monitor只是回放监视，不是麦克风；自动改路会破坏实验归因。
-->

---

<!-- _class: screenshot -->

## 8T 上的实时演奏工作台

![8T当前运行中的智能电子琴实时演奏页面](screenshots/cases/case3-performance-main-1920x1080.png)

在实时演奏工作区选择输入方式和音色，开始演奏后可在卷帘上查看音符。

<!--
截图说明

本轮在8T上采集当前Web服务页面；仓库另保留6张历史UI验收派生图。

- 本轮截图：证明页面、服务状态和前端资产可由8T加载。
- 历史派生图：证明当时的功能布局，不冒充本轮音频、时延或模型验收。
- 两组都不替代API、OM、音频设备和听感证据。

<div class="source">本轮清单：`capture-manifest.json`；历史派生清单：<a href="https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/historical-derivations.json"><code>historical-derivations.json</code></a>；教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-ui-guide"><code>src/experiment/case3.md</code> §9</a></div>


先总说明再展示。学生必须把“界面可用”与“模型、音频、时延可用”分开，不能根据截图填写性能或音质结论。后续当前截图是唯一本轮8T证据，历史图不得改变这个边界。

截图登记 ID 为 case3-performance-main，板型为 Ascend310B4 / 8T，尺寸为 1920×1080，文件大小为 94106 字节。
SHA-256 为 dc85e13522a2cff521d15ffb6c201efc189171d3050551429735d4fd274a945f。

截图来自8T当前运行的服务，系统状态条在截图时隐藏。页面能加载不等于音频设备、Piano OM、MIDI输入或端到端时延已通过；空卷帘只说明当前没有音符事件。
-->

---

<!-- _class: visual -->

## 电脑键盘与浏览器出声

<img src="../experiment/img3/case3-ui-computer-keyboard.png" alt="电脑键盘与浏览器出声" style="max-height:430px;max-width:100%;object-fit:contain">

选择「电脑键盘」和「当前浏览器」，点「开始演奏」。按 Z 弹出 C4。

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

---

<!-- _class: visual -->

## 实时演奏：触摸屏模式

<img src="screenshots/cases/historical/case3-touch-performance-redacted.png" alt="既有UI验收截图：实时演奏触摸屏模式" style="max-height:430px">

点按屏幕琴键，实时卷帘显示演奏音符。

<!--
历史 UI 验收截图 case3-touch-performance-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-touch-performance-redacted.png）。裁去含设备信息的页眉和页脚。

页面主体展示实时卷帘、13/25键选择和触控钢琴。截图不证明按键延迟、音频设备实际出声或Piano OM推理性能。
-->

---

<!-- _class: visual -->

## 实时演奏：实体MIDI模式

<img src="screenshots/cases/historical/case3-midi-keyboard-redacted.png" alt="既有UI验收截图：实时演奏实体MIDI模式" style="max-height:430px">

选择实体 MIDI 输入端口，查看实时演奏卷帘。

<!--
历史 UI 验收截图 case3-midi-keyboard-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-midi-keyboard-redacted.png）。裁去含设备信息的页眉和页脚。

该模式与触摸屏共享Piano-DDSP会话，但键数和输入来源不同。截图只证明界面状态，不证明实体MIDI端口当前仍连接或音符已被听到。
-->

---

<!-- _class: center -->

## 从状态检查到一次触控发声

1. 服务启动后打开演奏页面。在板端检查`http://127.0.0.1:8765/api/v1/status`，确认会话及实体音频输出已选定。
2. 调低输出音量，触屏按一个键。观察卷帘是否出现并结束一次音符事件。
3. 确认所选扬声器有声音，记录非静音PCM、欠载与削波。无声时先核对输出设备、静音和会话。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-deploy">页面与状态接口</a> · <a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-acceptance-order">功能验收顺序</a></div>

<!--
一次单音只验证触控、会话和发声链路。实体MIDI、整曲渲染和DDSP-VST双工需各自验证。
-->

---

<!-- _class: visual -->

## MIDI-DDSP：新建整曲渲染

<img src="screenshots/cases/historical/case3-midi-ddsp-render-redacted.png" alt="既有UI验收截图：MIDI-DDSP新建渲染" style="max-height:430px">

在「新建渲染」选择 ddsp-test.mid，核对声部和音色，点「开始渲染」。

<!--
历史 UI 验收截图 case3-midi-ddsp-render-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-midi-ddsp-render-redacted.png）。裁去含设备信息的页眉和页脚。

页面展示声部分离、乐器分配和文件卷帘。渲染任务完成图不等于模型数值一致性或输出音频已在实体设备验收。
-->

---

<!-- _class: visual -->

## MIDI-DDSP：音频库

<img src="screenshots/cases/historical/case3-midi-ddsp-library-redacted.png" alt="既有UI验收截图：MIDI-DDSP音频库" style="max-height:430px">

选中刚渲染的版本，将「播放位置」设为「当前浏览器」，点「浏览器播放」。

<!--
历史 UI 验收截图 case3-midi-ddsp-library-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-midi-ddsp-library-redacted.png）。裁去页眉和页脚，并遮盖设备信息区域。

音频库按MIDI源组织多个渲染版本，卷帘与播放目标必须同步切换。截图不证明WAV已完成、可播放或音质合格。
-->

---

<!-- _class: visual -->

## DDSP-VST：实时音色控制

<img src="screenshots/cases/historical/case3-vst-tone-redacted.png" alt="既有UI验收截图：DDSP-VST音色控制" style="max-height:430px">

停止钢琴会话，选择板端 USB 麦克风、音色和「当前浏览器」，点「启动」。

<!--
历史 UI 验收截图 case3-vst-tone-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-vst-tone-redacted.png）。裁去页眉和页脚，并遮盖设备信息区域。

页面展示音高、响度和音色控制区域。截图中实体输入未形成可听内容，不能证明Feature/Control OM、麦克风或音箱路径已验收。
-->

---

<!-- _class: visual -->

## DDSP-VST：输入门与安全状态

<img src="screenshots/cases/historical/case3-vst-gate-redacted.png" alt="既有UI验收截图：DDSP-VST输入门" style="max-height:430px">

安静等待校准，再用独立声源播放持续单音。听完点「停止」。

<!--
历史 UI 验收截图 case3-vst-gate-redacted.png（https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/cases/historical/case3-vst-gate-redacted.png）。裁去页眉和页脚，并遮盖设备信息区域。

输入门负责底噪校准、开启阈值、迟滞、保持与开闭时间。截图只证明控件和默认状态，不代表麦克风采到真实声音或安全静音已实测。
-->

---

<!-- _class: section -->

# 05

## 功能检查与课堂练习

---

<!-- _class: center -->

## 界面、模型和音频分别验收

| 证据层 | 需要证明 |
|---|---|
| 前端 | 布局、控件状态、卷帘与错误提示 |
| API/WebSocket | 请求要求、事件顺序和资源锁 |
| 模型 | 连续状态数值、OM加载与输入输出 |
| 音频 | 非静音PCM、设备路由、欠载、削波和听感 |

电脑键盘与浏览器出声、MIDI 渲染播放、麦克风变声均已通过人工验收。

<div class="source">教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-board-evidence">板端实测记录</a> · <a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-measured-results">长稳评价方法</a></div>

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

---

<!-- _class: center -->

## 隐私与证据发布边界

- 截图裁去IP、主机名、设备序列号和账号信息。
- 不展示真实麦克风波形、录音、说话内容或环境音。
- MIDI曲目只使用公开或确定性测试素材。
- 日志不保留用户音频、模型路径和完整环境变量。
- 发布截图时同时记录页面、视口和结论范围。

<div class="source">AGENTS约束：<a href="https://github.com/zhouxzh/Ascend310B/blob/main/AGENTS.md#documentation-workflow"><code>AGENTS.md</code>「Documentation workflow」</a>；教材：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-ui-guide"><code>src/experiment/case3.md</code></a></div>

<!--
本轮截图隐藏系统状态条；历史图使用物理裁切/脱敏派生文件，原图不再直链。两类截图都没有真实音频内容；发布新增截图时仍要重新核对设备和隐私字段。
-->

---

<!-- _class: center -->

## 课堂练习：从按键到出声

| 交付项 | 必填内容 |
|---|---|
| 工作流卡 | 输入、模型、状态、输出与时间尺度 |
| 资源卡 | 共享锁、冲突拒绝、停止与释放 |
| 界面卡 | 截图来源、视口、已有结论范围 |
| 模型卡 | ONNX/OM要求、连续状态对齐 |
| 音频卡 | 设备路由、PCM非零、欠载与削波 |

如果卷帘出现了音符，扬声器却没有声音，你会先检查哪一项？

<div class="source">作业：<a href="https://zhouxzh.github.io/Ascend310B/experiment/case3.html#src-experiment-case3-reproduction"><code>src/experiment/case3.md</code></a>；样例：<a href="https://github.com/zhouxzh/Ascend310B/blob/main/samples/case3/docs/02-webui.md"><code>samples/case3/docs/02-webui.md</code></a></div>

<!--
收尾再次强调“既有UI截图”标签。任何模型、音频或时延结论都需要本轮设备、命令、原始日志和对应验收协议。
-->
