# 案例 3：智能电子琴

数字乐器的音色生成既要描述音高、力度、起音和衰减等音乐控制信息，也要在有限计算资源下连续产生具有稳定听感的音频波形。传统采样合成依赖预先录制的声音素材，而直接生成波形的神经网络通常需要在音频采样率上执行高密度计算。可微分数字信号处理（Differentiable Digital Signal Processing，DDSP）将谐波振荡器、滤波噪声和混响等声学结构引入神经网络训练，使模型能够预测具有物理含义的控制量，再由数字信号处理模块完成波形合成。[DDSP论文][ref-ddsp-paper]给出了这一方法的系统论述。

将DDSP从研究模型迁移到边缘计算设备，并不只是完成模型格式转换。实时演奏需要维持毫秒级控制周期和连续循环状态，MIDI文件渲染需要处理完整乐曲的时序上下文，麦克风音色转换还涉及音高估计、噪声门、采样率转换和双工音频路由。这些任务具有不同的时间尺度和资源需求，能够集中体现神经网络推理、数字信号处理、实时调度与人机交互之间的协同关系。

基于上述背景，本案例以Ascend 310B为计算平台，选取复音钢琴演奏、MIDI文件音色渲染和单音音色转换三类任务，构建一套完整的DDSP实验系统。该案例既可用于理解Piano-DDSP、MIDI-DDSP与DDSP-VST的网络结构和控制机制，也可用于研究NPU推理与CPU音频合成的任务划分，以及模型在交互式数字乐器、自动音乐制作和边缘音频处理中的应用方式。

配套代码位于 [`samples/case3`](https://github.com/zhouxzh/Ascend310B/tree/main/samples/case3)。

## 案例目标与学习成果 {#src-experiment-case3-overview}

### 系统功能 {#src-experiment-case3-capabilities}

该Web工作站支持以下三类处理流程：

- **实时演奏**使用触摸屏、电脑键盘或实体MIDI键盘驱动Piano-DDSP OM，声音可从当前浏览器或开发板播放。实体MIDI键盘还可以发送力度、踏板和弯音。
- **MIDI-DDSP**用Expression和Synthesis OM组件将 `.mid` 或 `.midi` 文件渲染为多声部WAV，支持浏览器和开发板播放。
- **DDSP-VST**从USB摄像头或独立麦克风采集单音，通过Feature和Control OM实时变声，可选择11种音色。

设备页不参与音乐生成，它负责展示开发板、NPU、模型、音频、MIDI、蓝牙和Python环境状态，并提供独占的扬声器与麦克风测试。

### 学习目标与实验范围 {#src-experiment-case3-learning-outcomes}

读者将理解并复现以下内容：

1. DDSP以可解释控制量连接神经网络与音频合成模块的基本原理。
2. Piano-DDSP、MIDI-DDSP和DDSP-VST三套网络在输入、状态、时序和用途上的区别。
3. 自训练模型导出与上游TFLite模型迁移两类来源，以及ONNX、OM和板端推理之间的关系。
4. FastAPI、WebSocket、音频线程、MIDI状态机、资源互斥和文件产物如何协作。
5. React界面如何在触摸屏、桌面和移动视口中保持良好的可读性、可操作性与渲染效率。

本案例关注声音生成与实时音频处理，摄像头仅作为麦克风载体，不涉及图像分析。DDSP-VST Effect的研究对象限定为基频相对稳定的单音输入，复音分离与复杂声场建模不在讨论范围内。运行指标用于描述计算链路和资源状态；音色质量、声压与声学特性仍需通过独立的听音和测量实验评价。

## 器件与材料清单 {#src-experiment-case3-bom}

### 最小配置 {#src-experiment-case3-minimum-bom}

第一次试奏只需开发板、同一局域网内的电脑、普通键盘和电脑扬声器或耳机。触摸屏、实体MIDI键盘和麦克风按实验选配。

准备一块具备CANN、PyACL和对应SoC的OM支持的Ascend 310B开发板，配套使用符合板卡说明的电源和启动存储。让开发电脑和开发板接入同一可信局域网，以便构建、部署和访问网页。

若在开发板旁触摸演奏，准备支持浏览器全屏和多点触控的显示器，使用HDMI传画面、USB回传触控。板端可通过USB、板载音频或蓝牙A2DP接音箱或耳机，验收实时演奏时优先使用有线输出。

本案例支持通过Bluetooth A2DP连接蓝牙音箱和蓝牙耳机。蓝牙链路中的音频编码、无线传输和播放缓冲通常会增加端到端延迟，因此实时演奏时可能出现较明显的声音滞后，影响演奏反馈。该部分延迟来自蓝牙音频链路，不应归因于NPU推理性能；评价模型推理和实时合成能力时，应优先采用有线输出，或将蓝牙链路延迟作为独立分量测量。

### 完整功能配置 {#src-experiment-case3-full-bom}

以下型号构成本案例的验证配置，但不代表唯一可用品牌。

- **主机与联网**。一块 [Orange Pi AIpro][ref-orange-pi]、一台Windows或Linux开发电脑和一台局域网路由器。优先用Cat5e或更高规格的RJ45网线部署。
- **本地操作**。一台HDMI触摸显示器，用HDMI传画面、USB回传触控。实体演奏使用一台MIDIPLUS TINY 32键USB MIDI键盘。
- **音频**。一台EDIFIER M16 Pro USB音箱作为默认输出，一台UGREEN Camera 1080P提供麦克风输入。按设备准备USB和供电线。

### 可选扩展 {#src-experiment-case3-optional-bom}

- **无线或线路输出**。蓝牙音箱先在开发板配对，再确认PulseAudio中出现A2DP sink。低延迟验收使用有线输出。USB DAC或声卡插上后，确认它能被枚举为可用输出。
- **麦克风和踏板**。独立麦克风可改善单音输入的信噪比，选择实体capture source。延音踏板需由MIDI控制器上报标准CC64。

## DDSP原理 {#src-experiment-case3-ddsp-theory}

### 从采样合成到可微分DSP {#src-experiment-case3-ddsp-motivation}

传统采样合成器把大量录音映射到音高和力度区域，音色逼真但资产大，跨音高和连续控制依赖插值。端到端波形神经网络可以直接预测音频，却需要在音频采样率上输出大量数据，实时部署的计算量、状态和可解释性都更困难。

DDSP将振荡器、滤波器、包络和混响等数字信号处理模块写成可微形式，使这些模块能够参与梯度优化；部署阶段则由神经网络预测低维控制量，再由信号处理模块合成波形。[DDSP论文][ref-ddsp-paper]提出了这一建模框架，[官方代码][ref-ddsp-repo]给出了相应实现。

### 基频、谐波和相位 {#src-experiment-case3-harmonic-synthesis}

设采样率为 $f_s$，第 $n$ 个采样的基频为 $f_0[n]$。第 $k$ 个谐波的相位按下式累积：

$$
\phi_k[n+1] = \phi_k[n] + \frac{2\pi k f_0[n]}{f_s}.
$$

网络预测总幅度 $A[n]$ 和未归一化谐波参数 $z_k[n]$。使用非负映射和归一化得到谐波比例：

$$
c_k[n] = \frac{\operatorname{softplus}(z_k[n])}
{\sum_{j=1}^{K}\operatorname{softplus}(z_j[n]) + \varepsilon}.
$$

谐波信号为：

$$
x_h[n] = A[n]\sum_{k=1}^{K}c_k[n]\sin(\phi_k[n]).
$$

超过奈奎斯特频率的谐波必须被抑制，即 $k f_0[n] < f_s/2$。Piano-DDSP还预测 `inharmonicity`，用于表达钢琴弦的部分音偏离整数倍基频的现象。

### 滤波噪声、包络、重采样和混响 {#src-experiment-case3-noise-reverb}

噪声支路把白噪声 $w[n]$ 变换到频域，并用网络预测的频带幅度 $H_b[t]$ 构成时变滤波器：

$$
x_n[n] = \operatorname{ISTFT}\left(\operatorname{STFT}(w[n]) \odot H[t,f]\right).
$$

最终干声是谐波和噪声之和：

$$
x_{dry}[n] = g_h x_h[n] + g_n x_n[n].
$$

控制网络工作在 `50 Hz` 或 `250 Hz`，远低于 `16 kHz` 音频采样率，因此幅度、基频和频带系数需要插值到音频时间轴。混响可以是学习到的冲激响应 $r[n]$，也可以是FreeVerb风格反馈延迟网络：

$$
x_{wet}[n] = x_{dry}[n] * r[n], \qquad
y[n] = (1-m)x_{dry}[n] + m x_{wet}[n].
$$

![DDSP低速控制量、谐波噪声合成与音频输出](img3/ddsp-synthesis-flow-textbook.png){#fig:case3-ddsp-synthesis-flow width=143mm .center}

*图1　DDSP控制量与音频合成。*

### 参数如何改变听感 {#src-experiment-case3-perception}

- **音高与强弱**。`f0` 决定音高和滑音，误检底噪时会出现低音或抖动。幅度和响度决定音符包络，过大会削波，过小会使音色模型收不到有效输入。
- **音色与空间**。谐波影响明亮度和共鸣，高频过量会刺耳，归一化错误会改变总能量。噪声频带表现吹气、摩擦和击弦，过强会发出嘶声，全部关掉会显得不自然。混响提供空间感和尾音，全湿声容易掩盖起音并增加拖尾。
- **背景噪声**。噪声门阈值过低会持续触发，过高会吞掉轻声起音。

## 三套神经网络架构 {#src-experiment-case3-model-architectures}

### Piano-DDSP {#src-experiment-case3-piano-ddsp}

#### 模型来源 {#src-experiment-case3-piano-ddsp-origin}

本案例所用的Piano-DDSP不是对上游TensorFlow权重的格式转换，而是作者在独立的 [piano-ddsp-pytorch训练项目][ref-piano-pytorch]中完成的PyTorch实现与训练。网络设计以 [DDSP-Piano][ref-piano-ddsp] 的复音钢琴建模方法为基础，发布权重均由该项目在 [MAESTRO数据集][ref-maestro]上的训练过程产生，并由训练所得checkpoint导出为ONNX。因而，Piano-DDSP的研究链路是“结构复现与修改、PyTorch训练、ONNX导出、OM转换”，与本章另外两类模型的迁移来源有本质区别。

#### 网络实现 {#src-experiment-case3-piano-ddsp-implementation}

模型以MIDI音高、力度、踏板状态和钢琴录音域索引为条件，在 `16 kHz` 采样率下以 `250 Hz` 控制率工作，每个控制帧对应 `64` 个音频采样，并行描述最多 `16` 个声部。网络由全局上下文分支和共享权重的单声部分支构成。全局分支综合所有活动音符、踏板和钢琴嵌入，通过循环网络形成跨声部的上下文表示；单声部分支则为每个声部分别结合当前音符、延音阶段与全局上下文，预测幅度、谐波分布和噪声频带。音高支路进一步估计基频、弦间微小失谐与非谐性，从而表达钢琴弦的刚度及同音弦拍频。

这一分层结构兼顾了复音耦合与逐声部独立性：全局上下文反映踏板和同时发声音符对整体音色的影响，单声部循环状态保持各音符起音、持续和释放阶段的连续性。神经网络只预测声学控制量，谐波振荡、滤波噪声、相位累积与混响卷积由宿主端DSP完成，避免在高采样率上直接生成整段波形。

![Piano-DDSP的全局上下文、逐声部状态与CPU音频合成](img3/piano-ddsp-architecture-textbook.png){#fig:case3-piano-ddsp-architecture width=143mm .center}

*图2　Piano-DDSP的复音控制网络。*

#### 训练策略 {#src-experiment-case3-piano-ddsp-training}

MAESTRO提供时间对齐的钢琴音频与高精度MIDI。训练时，MIDI音符、击键力度和踏板控制构成条件序列，配对音频构成声学监督；录音年份映射为钢琴录音域索引，使模型能够学习不同乐器与录音环境之间的系统差异。训练、验证和测试按照数据集给定的乐曲划分组织，避免同一作品的不同演奏跨越数据子集而造成信息泄漏。

训练过程将音色控制与音高细节分阶段优化。首先关闭失谐支路，学习上下文网络、单声部控制网络、钢琴嵌入和混响，使模型建立稳定的幅度、谐波与噪声表征；随后固定主要音色通路，训练失谐、非谐性及其录音域嵌入；最后在音高支路生效的条件下微调控制网络，使频率结构与音色包络共同收敛。分阶段训练减少了幅度谱重建与细微音高偏差之间的相互干扰，也使不同结构方案能够用相同的数据与控制参数进行比较。

训练系统保留干声与混响声两条评价路径。干声约束主要考察振荡器控制和瞬态是否合理，混响声约束则用于评价最终听感及空间响应。对全湿声候选结构，还加入能量、起音和力度相关的感知约束，以抑制仅凭频谱损失获得低数值误差、却削弱击弦瞬态的情况。模型选择因此不能只依据单一损失值，还需要结合未见曲目的渲染结果和听音比较。

#### 面向实时部署的结构修改 {#src-experiment-case3-piano-ddsp-modifications}

为适应流式推理，训练实现将原本隐含在序列计算中的上下文状态和逐声部状态改为显式输入输出，使每次推理只处理一个控制帧，同时保持帧间递归关系。音符释放状态由宿主端维护，谐波相位、噪声重叠缓存和混响历史也位于模型之外；这样可以缩小ONNX计算图，由宿主程序统一处理状态复位、声部回收和按原顺序重放。面向Ascend转换时，GRU进一步等价展开为矩阵乘、门控激活和逐元素运算，以规避循环算子的精度与算子支持限制。展开只改变计算图的表示方式，不改变训练权重和递推方程。

本案例用相同的输入数据和状态传递方式训练并比较四类结构。

GRU基线复现上下文网络和单声部GRU，预测96个谐波和64个噪声频带，并采用学习型冲激响应。FiLM方案用钢琴嵌入调制全局特征，加入更深的单声部网络、联合非谐性模型、128个谐波和96个噪声频带，并用反馈延迟网络混响考察条件调制、容量与混响设计的影响。

全湿声校准有两个版本。GRU版保留基准控制网络，强化混响声、能量、起音和力度约束，用于观察感知目标对击弦和空间感的影响。FiLM版结合深层单声部网络、联合非谐性和学习型冲激响应，用于观察结构扩展与感知校准的联合效果。

这些结构名称表示建模假设，而不是预设的音质排序。不同方案在网络容量、谐波分辨率和混响表示上各有侧重，最终选择需要同时考虑闭环数值误差、实时预算和主观听音结果。

#### ONNX的输入、输出与导出验证 {#src-experiment-case3-piano-ddsp-onnx}

PyTorch控制网络按固定批量、单控制帧导出FP32 ONNX。模型读取音高、力度、踏板、钢琴索引及循环状态，输出合成控制量和下一帧状态。GRU和FiLM方案使用相同的输入格式和状态更新方式，谐波、噪声和混响输出按各自结构设置。

以16个声部为例，全局状态 `context_state` 的形状是 `[1,1,64]`，逐声部状态 `monophonic_state` 是 `[1,16,192]`。

下一帧要分别接收 `next_context_state` 和 `next_monophonic_state`，并保持声部顺序。交换两个声部的状态，会让一个音符沿用另一个音符的历史。

导出验证不仅比较单帧输出，还将上一帧状态连续反馈给下一帧，逐项对照PyTorch与ONNX Runtime的控制量和循环状态。这样可以发现单帧误差较小、但在长序列中逐步累积的偏差。通过该检验的ONNX才进入后续OM转换；此处的数值一致性仍不等价于音质评价或端到端音频延迟。

### MIDI-DDSP {#src-experiment-case3-midi-ddsp}

<!-- pdf-figure-here -->

![MIDI-DDSP的符号表情、帧级合成与逐声部混音](img3/midi-ddsp-architecture-textbook.png){#fig:case3-midi-ddsp-architecture width=143mm .center}

*图3　MIDI-DDSP的表情与合成网络。*

MIDI-DDSP适合离线处理已知的完整乐曲。物理MIDI键盘要求低延迟响应，不能直接沿用这种处理方式。

1. **预测演奏表情。** Expression Generator根据最多32个音符或休止符，预测音量、音量波动、颤音、亮度、起音和音量峰值位置六个控制量。
2. **生成合成参数。** Synthesis Generator使用64帧窗口，以250 Hz的控制频率生成音频控制量。

[MIDI-DDSP论文][ref-midi-ddsp-paper]和[官方仓库][ref-midi-ddsp-repo]解释了这种符号控制与音色合成的层级结构。

有状态的MIDI-DDSP模型分两步处理。第一步用前向和反向网络读取音符上下文，再结合上一步的控制量解码表情。第二步把音高、表情和乐器条件对齐到音频控制帧，分别计算前向和反向上下文，再解码基频和音色。前三个组件负责音符表情，后五个组件负责逐帧合成。需要后续音符的反向计算也解释了为什么整曲渲染和实时演奏的等待时间不同。

模型为单声部建模。程序先把MIDI分成单音声部，再按静态batch `1/2/4/8` 选择最小可容纳OM，生成每个stem，最后对齐并混音。双向上下文需要看到完整前后文，因此不能把这条链路直接放到按键后的 `4 ms` 实时路径中。

### DDSP-VST Feature与Control {#src-experiment-case3-ddsp-vst}

DDSP-VST Effect参考[上游DDSP-VST实现][ref-ddsp-vst]。其计算过程分为Feature与Control两级：Feature模型从滑动音频窗口估计基频和响度表征，Control模型结合循环状态生成谐波、噪声与幅度控制量。两级模型的分离使音频特征提取与乐器音色建模能够采用不同的状态更新方式。

```{=latex}
\Needspace{.42\textheight}
```

![DDSP-VST的Feature与Control网络、GRU回路及音频DSP](img3/ddsp-vst-architecture-textbook.png){#fig:case3-ddsp-vst-architecture width=143mm .center}

*图4　DDSP-VST的Feature和Control网络。*

1. **Feature OM** 每次读取 `float32[1024]` 音频窗口，在16 kHz下每隔320个采样更新一次，即50 Hz。它输出 `f0_scaled[1]`、`pw_scaled[1]`、`f0_hz[1]` 和 `pw_db[1]`。
2. **Control OM** 每20 ms读取 `state[512]` 及两个缩放后的特征，输出 `amplitude[1]`、`harmonics[60]`、`noise_amps[65]` 和下一帧的 `state_out[512]`。

Control模型覆盖巴松、单簧管、长笛、口风琴、萨克斯、西塔琴、长号、小号、大号、小提琴和人声音色，共11类。不同音色使用相同的输入格式和状态更新方式，但通过各自的模型参数形成不同的谐波和噪声分布。

### 三套网络对比 {#src-experiment-case3-model-comparison}

- **Piano-DDSP**用于实时复音演奏，以250 Hz更新16声部的控制量，只使用当前输入和过去状态。
- **MIDI-DDSP**用于整曲渲染，以250 Hz生成控制量。模型可以利用整首乐曲的前后文，CPU再将各单音声部混成WAV。
- **DDSP-VST**用于实时单音变声，以50 Hz更新控制量，结合滑动音频窗口和前一帧状态。这相当于每20毫秒更新一次。NPU预测控制量，CPU根据控制量合成波形。判断能否实时播放时，两部分都要计时。

## 模型转换与数值验证 {#src-experiment-case3-model-deployment}

### 两类模型来源 {#src-experiment-case3-model-download}

三套网络进入Ascend部署链之前具有两种不同来源，不能将其笼统表述为同一种“模型下载”过程。

Piano-DDSP从作者基于DDSP-Piano训练的PyTorch checkpoint导出因果、显式状态的ONNX。两套Google模型都来自TFLite。MIDI-DDSP按层级生成过程重构为静态ONNX组件，将双向及自回归状态显式化。DDSP-VST分别导出流式Feature和Control ONNX，并显式传递Control的循环状态。

Piano-DDSP的训练代码与模型修改见 [piano-ddsp-pytorch][ref-piano-pytorch]，导出的ONNX模型发布在 [Piano-DDSP模型仓库][ref-hf-models]。MIDI-DDSP与DDSP-VST分别参考 [Google MIDI-DDSP][ref-midi-ddsp-repo] 和 [Google DDSP-VST][ref-ddsp-vst] 的实现。固定模型来源的意义在于使后续差异可以归因于图变换、精度配置或硬件执行，而不是上游权重的变化。

### 从TFLite转为ONNX {#src-experiment-case3-tflite-onnx}

将TFLite转成ONNX时，需要保持原模型处理数据的顺序和逐帧状态更新方式。DDSP-VST的Control模型原本包含循环控制流；转换时将其改写为单步计算图，把上一帧GRU状态作为输入、下一帧状态作为输出，并将幅度非线性、谐波归一化和奈奎斯特频率屏蔽纳入同一图中。Feature模型则保持滑动音频窗口与固定步长，使基频和响度估计与上游实时处理的时间尺度一致。验证时需要连续输入多帧信号，因为循环状态的误差不会在孤立单帧测试中充分显现。

MIDI-DDSP的转换更为复杂。Expression Generator与Synthesis Generator同时包含双向上下文和自回归解码，若简单按窗口截断，会破坏完整乐曲的前后文。本案例将其分解为上下文编码、条件预处理、自回归解码、基频解码和音色控制等八类组件，显式传递各级状态，并通过有效帧掩码保持填充区域不参与统计。该设计既满足ONNX静态形状约束，又保留完整MIDI序列上的前后文和逐帧状态更新。

具体转换遵循以下方法：

1. 以TFLite模型和一组连续参考输入为起点，记录初始状态、逐帧输出及状态演化，而非只保存孤立样本。
2. 识别TFLite子图中的常量权重、张量布局、门控顺序和后处理操作，逐项核对输入输出张量的形状、类型和含义。
3. 将动态循环和张量列表改写为固定形状的单步或分段ONNX图，把所有跨调用信息显式表示为状态输入输出。
4. 对广播、归一化、填充掩码和非线性后处理逐项对齐，避免框架默认处理方式的差异改变声学控制量。
5. 使用相同输入连续运行TFLite与ONNX，比较控制量、离散采样结果和循环状态；通过闭环对照后再执行ONNX结构检查。

两类转换均以TFLite输出为参考，比较连续控制量、离散采样结果和状态演化；只有当ONNX在相同输入下保持规定误差范围内的一致性，才能进入硬件编译阶段。这种做法把“模型可以被转换”与“转换后仍实现同一算法”区分开来。

### ONNX到OM的转换与验证 {#src-experiment-case3-atc-pipeline}

![模型来源校验、ONNX验证、板端ATC转换与OM发布](img3/model-deployment-pipeline-textbook.png){#fig:case3-model-deployment-pipeline width=143mm .center}

*图5　从ONNX验证到OM发布。*

ONNX首先按照 [ONNX官方规范][ref-onnx]检查计算图、张量名称、形状和数据类型，再由与开发板匹配的CANN工具链转换为OM；ATC参数及目标芯片配置应以 [Ascend CANN官方文档][ref-ascend]为准。精度模式不是孤立的编译选项，而会改变循环状态和声学控制量的数值行为，因此不同网络应依据参考误差与实时预算分别确定，不能仅以转换成功或模型文件大小作为选择标准。

验证分为四个相互衔接的层次：

1. **核对结构**。逐项比对OM与ONNX的张量名称、形状、类型和状态维度。
2. **比较数值**。用固定输入和连续状态回路比较ONNX与OM，确认误差受控且没有NaN或Inf。
3. **测量时延**。预热后统计延迟分布，用高百分位判断推理能否稳定赶上控制周期。
4. **检查音频**。确认输入输出非静音、缓冲与设备路由正常，检查削波和长时间运行中的状态增长。

其中，Piano-DDSP尤其需要考察全局状态与逐声部状态的长期累积误差；MIDI-DDSP需要保持双向上下文、自回归采样和整曲统计；DDSP-VST则需要联合验证Feature与Control的控制周期。检查时固定输入序列和初始状态，先比较第一帧，再把各自的输出状态送回下一帧。若差异逐帧增大，优先检查状态回传的次序和精度。

### 板端模型的运行条件 {#src-experiment-case3-runtime-model-boundary}

三套模型在板端统一用PyACL调用OM。如果输入输出的张量规格不匹配、循环状态有误或音频设备不可用，程序会结束会话并释放资源。ONNX和TFLite用于对照输出数值，性能测试在板端运行OM并检查完整的音频流程。

### 转换后，音色参数会变多少 {#src-experiment-case3-precision}

以8T上的DDSP-VST小提琴Control为例。让每个模型把自己的GRU状态传给下一帧，逐帧与ONNX Runtime的FP32输出比较。用归一化均方根误差（NRMSE）衡量偏差，数值越小，越接近参考输出。

从FP16改用混合精度后，幅度误差从0.1803% 降至0.0646%，有效谐波幅度误差从0.2326% 降至0.0880%，噪声系数误差从0.3515% 降至0.1916%，GRU状态误差从0.1840% 降至0.0880%。幅度影响响度，谐波与噪声的比例影响音色。要判断差别能否听出来，还需在相同音量下试听。

## 三套网络的板端实测 {#src-experiment-case3-model-results}

### 相同输入下的双板表现 {#src-experiment-case3-native-310b1-results}

**表1　8T与20T原生OM实测对照**

| 链路 | 指标 | 8T（310B4） | 20T（310B1） |
| --- | --- | ---: | ---: |
| Piano-DDSP | 单帧P95（ms） | 1.060 | 0.882 |
| | 单帧P99（ms） | 1.098 | 1.028 |
| MIDI-DDSP | 整曲渲染（s） | 16.339 | 16.015 |
| DDSP-VST | Feature P95（ms） | 10.144 | 5.228 |
| | Control P95（ms） | 1.008 | 0.796 |
| | 双模型同帧P95（ms） | 11.137 | 5.976 |

两块板生成的WAV均为12.936秒。20T的WAV实测PCM16峰值为2316。

两块板使用相同计时脚本，OpenMP和OpenBLAS均为1个线程。Piano-DDSP使用FiLM-FDN模型做闭环测试，输入MIDI音高60、力度96，预热30帧后计时1,000帧，末帧基频均为261.626 Hz。MIDI-DDSP用同一份30音符的 `ddsp-test.mid`，以小提琴音色、48 kHz和随机种子 `1201103` 在各板渲染一次。DDSP-VST以16 kHz的440 Hz数字单音驱动Feature＋Violin Control闭环，预热30帧后计时300帧，两板基频中位数均为440.702 Hz。

440.702 Hz与输入的440 Hz相差0.702 Hz，反映了这段数字单音的音高估计偏差。计算模型转换误差时，比较的是相同输入下OM和参考模型的输出。

首次加载模型还涉及文件读取和内存分配。若想知道按键后是否会卡顿，可以分开测量第一次调用和连续演奏时的调用，避免用启动时间估算每个音符的延迟。

### 钢琴控制网络与变声音色的单次耗时 {#src-experiment-case3-om-timing}

两块板共有24种相同版本的模型。下面只比较这部分模型，避免把模型种类和精度的差别混入耗时对照。

弹下一个琴键，控制网络要在下一个控制周期到来前给出合成参数。换一种网络，这一步要花多长时间？图6和图7把每个OM单独取出，输入缓冲区和循环状态都置零。预热10次后连续执行150次，按顺序分为三组，每组50次，每次等设备完成再停止计时。这里测的是一次模型调用，表1的闭环测试还要把本帧的状态送入下一帧。

![四种钢琴控制网络在两块板上的单次执行耗时](img3/piano-performance.png){width=143mm}

*图6　Piano-DDSP四种控制网络的单次执行耗时P95*

比较两个GRU版本，同一块板上的两组柱子很接近。再看FiLM的两个版本，20T上采用反馈延迟网络（FDN）时为0.346 ms，换成全湿声冲激响应（IR）版本后为0.763 ms。这两种模型的结构和训练目标都有差别。选用音色时还要试听起音、延音和混响，单看推理耗时无法判断音质。

![十一种混合精度音色控制模型的双板耗时](img3/vst-performance-book.png){width=143mm}

*图7　DDSP-VST十一种混合精度Control模型的单次执行耗时P95*

麦克风变声时，Feature先估计音高等特征，Control再根据这些特征生成音色参数。图7只比较后一步。11种音色在两块板上的P95都低于0.5 ms，而共用的Feature在8T和20T上分别约为9.41 ms和4.52 ms。遇到变声断续时，先检查特征提取和音频缓冲，再看切换音色是否有影响。判断能否赶上20 ms控制周期，应看表1中同一帧连续执行两个模型的结果。

### 一首MIDI曲子的时间花在哪里 {#src-experiment-case3-midi-components}

用表1的曲目、音色和随机种子再各渲染一次，两块板都生成了12.936秒的音频。8T用时16.258秒，20T用时15.993秒。要找出最值得优化的组件，可以把每个组件的平均调用耗时乘以调用次数，再比较累计值。

![同一首曲子中八个MIDI-DDSP组件各自的推理耗时占比](img3/midi-performance.png){width=143mm}

*图8　渲染同一首曲子时，八个MIDI-DDSP组件的推理耗时占比*

以20T为例，基频解码调用了43次，平均每次31.65 ms，合计约1.36秒。音色预测只调用一次，却要处理长度为65,536帧的固定输入，耗时约4.05秒。图8的分母是八个组件的累计推理时间，8T为6.37秒，20T为5.81秒。整曲渲染还包括加载模型、合成声音和写入WAV等工作。

![长序列音色预测的设备迭代、执行和等待时间](img3/timbre-performance.png){width=143mm}

*图9　msprof记录的音色预测模型单次迭代耗时与任务间等待时间*

为什么20T渲染整曲略快，单独做音色预测却更慢？回到固定零输入，用msprof在预热后记录5次迭代。图9中，20T每次迭代内各项任务的执行时间累计约2.13秒，比8T的3.34秒短。但20T的任务间等待累计约1.69秒，8T只有约0.20毫秒。把等待也算进去，就能解释这次设备迭代耗时的差异。要判断等待由什么引起，还需检查相邻任务的依赖和调度。

## 系统总体架构与完整流程 {#src-experiment-case3-system-architecture}

### 三条业务链 {#src-experiment-case3-three-flows}

![实时钢琴、MIDI文件渲染和麦克风音色转换](img3/three-workflows-textbook.png){#fig:case3-three-workflows width=143mm .center}

*图10　实时钢琴、离线MIDI渲染与麦克风音色转换。*

三条链路共享NPU和音频设备，但采用不同的时间模型。Piano-DDSP每 `4 ms` 更新一次控制量；MIDI-DDSP利用完整乐曲上下文离线生成WAV；DDSP-VST每 `20 ms` 处理一帧音高和响度控制。因此，三条链路需要分别设计状态管理、调度和缓冲策略。

### 硬件连接 {#src-experiment-case3-hardware-connection}

![Ascend 310B开发板与触摸屏、MIDI和音频设备的接线](img3/hardware-connections-textbook.png){#fig:case3-hardware-connections width=143mm .center}

*图11　智能电子琴的硬件连接。*

应按设备标识选择输入输出。程序不会在摄像头或音箱断开后静默切换到其他设备，也不会把PulseAudio输出监听源用作麦克风输入。显式路由可以避免意外回放系统声音、产生反馈或将测试信号发送到错误的音频设备。

<!-- pdf-needspace: 6 -->

### 开发电脑与开发板的分工 {#src-experiment-case3-runtime-boundary}

![开发电脑和开发板的职责及部署路径](img3/runtime-boundary-textbook.png){#fig:case3-runtime-boundary width=143mm .center}

*图12　开发电脑与开发板的职责。*

在开发电脑编辑源码、运行普通Python单元测试，用npm安装依赖、测试并构建前端，也可下载并校验发布模型。将校验后的模型和构建产物部署到开发板，再在板端执行ATC转换、PyACL和OM推理，用 `npu-smi` 查看设备，并检查PulseAudio实体路由和实际听音。

## 后端设计 {#src-experiment-case3-backend}

### 服务分层与作业模型 {#src-experiment-case3-fastapi}

后端以FastAPI为服务框架，统一提供静态界面、控制接口、实时事件和文件访问。耗时的MIDI渲染交给后台作业，HTTP请求可以在渲染完成前返回。

![FastAPI后端的控制、互斥、执行、事件与存储](img3/backend-architecture-textbook.png){#fig:case3-backend-architecture width=143mm .center}

*图13　FastAPI后端与音频资源协调。*

MIDI-DDSP渲染采用异步作业模型。输入MIDI、声部分配、模型选择与合成参数共同确定一次渲染上下文，输出WAV与任务元数据构成可追溯的结果版本。关系数据库只承担索引和检索功能，原始MIDI、音频产物及其元数据仍是实验记录的主体；这种安排既支持同一乐曲的多方案比较，也避免界面状态成为唯一的数据来源。

### 资源互斥与实时钢琴 {#src-experiment-case3-resource-coordinator}

资源协调层对以下会占用NPU或物理音频设备的流程实行互斥：

- 触摸屏、电脑键盘与实体MIDI键盘共享同一个Piano-DDSP实时会话；
- DDSP-VST Effect双工链路；
- MIDI-DDSP板端WAV播放；
- 麦克风输入测试；
- 扬声器左右声道测试。

冲突请求会被显式拒绝，而不是让多个任务同时打开同一硬件。会话在正常停止、异常退出或设备断开时均需释放资源；设备和模型的实际路径由后端管理，浏览器只表达选择意图。由此可以把一次实验的输入、模型与输出路由固定在明确的资源组合上。

实时钢琴在独立常驻进程中维持神经状态和音频状态。MIDI按下事件立即进入状态机，过早到达的释放事件只延长合成内部的最小发声门限，从而避免一次浏览器刷新周期内的快速点按退化为零长度声音。重复音符、延音踏板、声部替换和异常断开都在同一状态机中处理，以保证有限声部槽位能够被确定地占用和回收。

合成结果先写入有界队列，再依据交互延迟与抗抖动需求组合为不同长度的音频块。较短的缓冲提高按键响应，但对推理抖动和设备调度更敏感；较长的缓冲能够提高连续性，却增加演奏反馈延迟。合成增益、系统混音器音量和音箱硬件音量属于三个独立控制层，评价时应分别记录，避免把音量变化误判为模型幅度变化。

### DDSP-VST音频线程与安全控制 {#src-experiment-case3-effect-runtime}

Effect先把摄像头采集的48 kHz双声道信号混为单声道，再重采样到16 kHz。每次取1024个采样点作为分析窗口，窗口向前移动320个采样点。特征模型（Feature OM）提取声音特征，控制模型（Control OM）生成合成参数，最后由DDSP合成并输出48 kHz双声道音频。

输入和输出使用 `parec`、`paplay` 对应的PulseAudio source/sink，不使用monitor，也不在设备丢失后自动改路。

噪声门先校准环境底噪，再用开启阈值、迟滞、保持、开启和关闭时间平滑门增益。默认只输出转换后的声音，输出增益为 `-18 dB`。持续过载会进入明确的安全静音，并在状态和WebSocket中报告；不会继续输出可能削波的声音。

![DDSP-VST实时效果会话的启动、失败和有序停止](img3/ddsp-vst-sequence-textbook.png){#fig:case3-ddsp-vst-sequence width=143mm .center}

*图14　DDSP-VST会话的启动与停止。*

### 查询、命令与实时事件 {#src-experiment-case3-api}

用 **REST查询**读取模型、设备、系统状态和历史作业的快照。用 **REST命令**启停会话、改参数、发起渲染或测试设备，由服务端检查资源条件并返回结果。

音符边沿、踏板变化、作业进度、设备变化和实时指标通过 **WebSocket** 推送，避免轮询漏掉短事件。MIDI、WAV、录音和报告通过独立的文件接口传输。

浏览器提交模型和设备的编号及允许范围内的参数，由服务端确定实际使用的模型和设备。连接中断后，浏览器先重新查询当前状态，再继续接收实时事件。例如，重新连接后先读取 `/api/v1/status`，根据返回的当前状态恢复页面，再决定是否需要重新启动演奏。由于服务直接控制音频与模型资源，部署范围应限定在可信网络中。

## 前端设计 {#src-experiment-case3-frontend}

### 信息架构与状态同步 {#src-experiment-case3-frontend-stack}

前端以React、TypeScript和Canvas构成交互层，按照实时演奏、MIDI文件渲染、麦克风音色转换和设备管理四类任务组织顶层信息。触摸琴键与实体MIDI键盘共享同一实时演奏工作区和后端会话，只在输入方式上切换，避免把同一模型和参数拆成两套彼此漂移的界面。

界面状态分为三类：用户偏好、服务端快照和实时事件。音色显示方式、键盘范围等偏好可以保存在浏览器中；模型可用性、设备选择和会话生命周期以服务端为准；音符、作业进度和音频指标则由事件流更新。恢复页面时先读取快照，再接续事件，能够在刷新或短暂断线后重新建立一致状态。会话运行期间锁定会改变模型或设备归属的选项，以免界面选择与实际音频链路脱节。

低频状态采用周期性查询，短暂变化采用WebSocket推送。工作区按需加载，包含连续动画的视图在不可见时暂停绘制，使界面更新不会与音频线程争夺不必要的CPU时间。运行、不可用、故障、输入门和安全静音等状态同时使用文字、图标和颜色表达，保证信息不依赖单一视觉通道。

### 两个钢琴卷帘的时间模型 {#src-experiment-case3-canvas}

实时卷帘以WebSocket音符边沿为时钟，缓存键位和网格，只更新新增轨迹与当前按键。它限制刷新率、像素密度和历史长度，空闲时停止绘制。

文件卷帘以完整MIDI时间轴和播放位置为准，将静态网格、音符和动态光标放在不同Canvas层，避免为每个音符创建界面节点。

实时卷帘保留短音符的最小可见高度；状态快照只用于重新同步当前按键，不能反推已错过的短音符。文件卷帘支持声部颜色、拍号网格、缩放、拖动、进度光标和活动音符，但不是MIDI编辑器。

### 触摸屏、桌面和手机布局 {#src-experiment-case3-responsive}

响应式设计不以某一种屏幕尺寸作为成立条件，而以内容优先级、可用空间和输入方式决定布局。宽视口并排显示控制面板与主要可视化区域，空间收窄时依次换行或折叠次要信息；钢琴键盘和卷帘保持自身比例并在容器内缩放。触控目标应留有足够间距，连续滑块与离散命令采用不同控件，文本标签不得因缩放而被截断。

移动布局将高频工作流保留在可达位置，并处理浏览器安全区；桌面布局则强调横向比较和键盘焦点。所有布局都应避免文档级横向滚动、控件重叠和状态跳动，同时保留页签的键盘切换、屏幕阅读器可读的控件名称和清晰的焦点顺序。由此，界面可以适应不同显示设备，而不把案例能力绑定到某一分辨率或物理尺寸。

## 从零复现实验 {#src-experiment-case3-reproduction}

### 接线与启动检查 {#src-experiment-case3-bringup}

只用电脑键盘和浏览器时，直接接通网络和电源，执行 `ip -4 address` 查找板端局域网地址。使用外设时，再按以下步骤接线和检查。

1. 断电状态连接开发板电源、启动存储、HDMI屏幕和USB触控线。
2. 连接音频输出、摄像头或独立麦克风以及MIDI键盘；高功耗USB设备较多时使用合规的独立供电Hub。
3. 连接网线或Wi-Fi，启动开发板，确认触摸和桌面正常。
4. 在开发板查看IPv4、USB、ALSA/PulseAudio 和MIDI；这些是板端只读诊断，不在开发电脑执行。

```bash
ip -4 address
lsusb
pactl list short sinks
pactl list short sources
cat /proc/asound/cards
cat /proc/asound/seq/clients
```

在 `pactl list short sources` 中，麦克风应显示为实体capture source。名称以 `.monitor` 结尾的条目是输出回放监视源，不能用于DDSP-VST或麦克风输入测试。

### 在开发板准备模型和课堂曲目 {#src-experiment-case3-board-setup}

在开发板上使用完整的教材仓库。仅在首次安装时克隆仓库。

```bash
git clone https://github.com/zhouxzh/Ascend310B.git ~/Ascend310B
```

在电脑和板端分别进入仓库，运行 `git rev-parse HEAD`，确认两端都是课程指定的同一提交。已有仓库先用 `git status --short` 检查并保留本地改动。

```bash
cd ~/Ascend310B/samples/case3 || exit 1
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -m pip install -r requirements.txt || exit 1
python scripts/download_models.py && python scripts/download_models.py --check || exit 1
python scripts/download_datasets.py && python scripts/download_datasets.py --check || exit 1
```

脚本从 `models/manifest.json` 读取文件清单，再从[教材模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case3) 下载对应芯片的文件。OM分别保存在 `models/om/8T/` 和 `models/om/20T/`。看到本案例的算力和已校验文件数后再继续。`--check` 只在本地核对字节数和SHA-256。

如果镜像尚未同步，可在当前终端切换到源站，再重新下载并校验。

```bash
export HF_ENDPOINT=https://huggingface.co
```

数据脚本会解出 `data/ddsp-test.mid`。这首曲子有30个音符，后面用它练习渲染。

Piano-DDSP的四份验证记录随本板模型下载。程序根据 `models/.active-tier` 选择算力。

### 工作台部署与启动 {#src-experiment-case3-deploy}

在开发电脑的仓库根目录执行以下命令。把 `ascend8t` 换成指向目标板的SSH别名或 `HwHiAiUser@开发板地址`。先确认旧工作台已停止。

```powershell
cd samples\case3
python tools/deploy_webui.py ascend8t
```

脚本在电脑上安装依赖、运行测试、构建页面。开发板核对提交和文件校验值后切换前端。只想检查传输时追加 `--check-only`。

回到开发板终端，执行下面的启动命令。电脑浏览器打开日志中的局域网地址（端口 `8765`），选择电脑键盘和当前浏览器试奏。

```bash
cd ~/Ascend310B/samples/case3 || exit 1
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/download_models.py --check || exit 1
python scripts/check_webui_env.py || exit 1
python scripts/run_webui.py
```

若模型校验失败，先核对板型和缺失文件。若模型校验通过而环境检查失败，则查看当前Python环境和音频设备。服务启动后，在浏览器打开开发板的8765端口，确认能读到当前状态，再选择音色。

### 用ChatGPT或DSH辅助排查 {#src-experiment-case3-vibe}

在ChatGPT中附上终端输出，或在案例目录中打开DSH。先检查版本、模型和页面，再根据报错决定如何处理。可使用下面的提问。

> 请分清哪些检查在电脑上做，哪些在开发板上做。先比较两端的Git提交，再依次核对板端模型、网页运行环境和服务状态。指出最先失败的一步和验证方法，先不要重装或重启。

可用下列命令复核回答。第一行在两端分别执行，第二、三行在开发板的案例目录执行，最后一行在板端服务启动后执行。

```bash
git rev-parse HEAD
python scripts/download_models.py --check
python scripts/check_webui_env.py
curl -fsS http://127.0.0.1:8765/api/v1/status
```

模型检查读取本地清单和文件，环境检查核对Python、CANN和前端入口。状态接口能响应后，仍需按键试听。

## 逐页界面与操作说明 {#src-experiment-case3-ui-guide}

本节截图用于说明界面和操作。更新的演奏、音频库与音色转换画面取自8T开发板。板端地址、音色和外设随课堂配置变化。判断NPU是否能运行时，结合设备可见性、模型加载状态和OM推理结果。

### 实时演奏 / 触摸屏 {#src-experiment-case3-ui-touch}

![实时演奏工作区的触摸屏模式](img3/ui-touch-performance.png){width=100% .center .text-flow}

*图15　实时演奏工作区的触摸屏模式*

1. 在「实时演奏」选「触摸屏」，设置音色与音频输出，点「开始演奏」。
2. 点按屏幕琴键，确认声音和卷帘音符同步出现。用「八度」调整音域，演奏结束后点「停止」。

### 实时演奏 / MIDI键盘 {#src-experiment-case3-ui-midi-keyboard}

![实时演奏工作区的MIDI键盘模式](img3/ui-midi-keyboard.png){width=100% .center .text-flow}

*图16　实时演奏工作区的MIDI键盘模式*

1. 把实体MIDI键盘接到开发板。在「实时演奏」选「MIDI键盘」，选择对应的输入端口和音频输出。
2. 点「开始演奏」，在实体键盘上弹几次轻音和重音，核对屏幕高亮和卷帘。换端口前先点「停止」。

### 实时演奏 / 电脑键盘 {#src-experiment-case3-ui-computer-keyboard}

![电脑键盘模式选中当前浏览器，钢琴上显示双排键位和重叠音](img3/ui-computer-keyboard.png){width=100% .center .text-flow}

*图17　电脑键盘模式与浏览器音频输出*

电脑与开发板连在同一个局域网时，可以用电脑的键盘和扬声器完成首次试奏。

1. 在电脑浏览器打开开发板的工作台地址。进入「实时演奏」，选择「电脑键盘」。
2. 将「音频输出」设为「当前浏览器」，低音量起步，点击「开始演奏」。
3. 按`Z`弹C4。依次按`M`、`,`、`.`、`/`，应听到B4、C5、D5、E5，并看到卷帘上出现四个音符。完成后点「停止」。

<!-- pdf-needspace: 8 -->

**表2　电脑键盘音域与键位**

| 音域 | 白键 | 黑键 |
| --- | --- | --- |
| C4至B4 | `Z X C V B N M` | `S D G H J` |
| C5至C6 | `Q W E R T Y U I` | `2 3 5 6 7` |
| 下排延伸至E5 | `,`弹C5，`.`弹D5，`/`弹E5 | 通过上排演奏 |

演奏前，先把焦点从参数输入框移回演奏区。初始音域为C4至C6，按左右方向键可按八度移动音域，按住空格键可延音。再次打开页面时，浏览器会沿用上次保存的音域。

两排按键的音域有一部分重叠。Q键和逗号键对应同一个音，W键和句点键、E键和斜杠键也分别对应同一个音。同时按住一对重叠键时，只会听到一个音。松开其中一个键，另一个键仍然按住，声音就会继续。

### MIDI-DDSP音频库 {#src-experiment-case3-ui-library}

![MIDI-DDSP音频库页面](img3/ui-midi-ddsp-library.png){width=100% .center .text-flow}

*图18　MIDI-DDSP音频库页面*

1. 在「音频库」选择曲目和渲染版本。库中没有WAV时，先到「新建渲染」生成一份。
2. 在「播放位置」选择「当前浏览器」，等音频加载后点「浏览器播放」，查看卷帘光标是否随播放推进。
3. 在放大视图开启自动跟随。进入曲中后，光标应稳定在视窗左侧约三成处，音符向左移动。暂停、拖动播放位置再继续，检查声音与光标是否同步。曲首和曲尾受时间轴边界限制，光标会移动。

### MIDI-DDSP新建渲染 {#src-experiment-case3-ui-render}

没有现成的MIDI文件时，可以从[电子琴练习包](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main/case3)取 `ddsp-test.mid`。这段小提琴旋律只有一个声部，共30个音符。包内还有440 Hz单音WAV，可用独立设备播放，供后面的麦克风变声练习使用。

![MIDI-DDSP新建渲染页面](img3/ui-midi-ddsp-render.png){width=100% .center .text-flow}

*图19　MIDI-DDSP新建渲染页面*

1. 打开「新建渲染」，选择 `ddsp-test.mid`，或上传 `.mid`、`.midi` 文件，检查卷帘中的声部分配和每个声部的音色。
2. 选定模型包后点「开始渲染」。完成后可下载WAV，也可到「音频库」选择新版本播放。

### DDSP-VST音色 {#src-experiment-case3-ui-vst-tone}

![DDSP-VST音色页面](img3/ui-ddsp-vst-tone.png){width=100% .center .text-flow}

*图20　DDSP-VST音色页面（选择USB摄像头麦克风和「当前浏览器」）*

1. 停止实时演奏后进入「DDSP-VST」，选择开发板识别的实体麦克风，例如 `USB CAMERA Analog Stereo`。选好音色和「当前浏览器」或板端音箱，点「启动」。
2. 安静等待校准完成，再用独立声源播放稳定的单音，听取转换结果。结束时点「停止」。若「输入」为空，到「设备」检查麦克风。

### DDSP-VST输入门 {#src-experiment-case3-ui-vst-gate}

![DDSP-VST输入门页面](img3/ui-ddsp-vst-gate.png){width=100% .center .text-flow}

*图21　DDSP-VST输入门页面*

1. 在变声运行时打开「输入门」，保持安静并点「重新校准」，等待界面显示底噪和门限。
2. 用稳定单音试验输入门。底噪触发时提高开启门限，轻声被截断时适当降低门限。门在阈值附近频繁开关时可调大迟滞。

### DDSP-VST效果 {#src-experiment-case3-ui-vst-effects}

![DDSP-VST效果页面](img3/ui-ddsp-vst-effects.png){width=100% .center .text-flow}

*图22　DDSP-VST效果页面*

1. 在「效果」从默认的 `-18 dB` 输出增益开始试听。默认混响为0，可逐步调高并听尾音变化。
2. 若出现「安全静音」，点「停止」，检查输入电平和增益后再试。

### 设备概览 {#src-experiment-case3-ui-device-overview}

![设备概览页面](img3/ui-devices-overview-book.png){width=100% .center .text-flow pdf-width=141mm pdf-details="9,240,800,151;800,292,9,151"}

*图23　设备概览页面*

1. 打开「设备概览」，确认开发板在线、可见NPU，所需的OM模型已列出。
2. 按实验检查音频输出、实体麦克风或MIDI端口。选好设备后，回到对应工作区实际试奏或播放。

<!-- pdf-needspace: 35 -->

### 音频输出与扬声器测试 {#src-experiment-case3-ui-audio-output}

下图展示音频输出和扬声器测试控件。PDF展示完整操作区，网页版保留整个页面。

![音频输出与扬声器测试页面](img3/ui-devices-audio-output-book.png){width=100% .center .text-flow pdf-details="912,212,12,500"}

*图24　音频输出与扬声器测试页面*

1. 在「设备」页选择音频输出，设定测试声道，并从较低增益开始。
2. 点「开始测试」，听选定声道是否发声，同时观察左右声道电平。需要提前结束时点「立即停止」。

### 音频输入与麦克风测试 {#src-experiment-case3-ui-audio-input}

下图展示音频输入和麦克风测试控件。PDF展示完整操作区，网页版保留整个页面。

![音频输入与麦克风测试页面](img3/ui-devices-audio-input-book.png){width=100% .center .text-flow pdf-details="912,212,12,500"}

*图25　音频输入与麦克风测试页面*

1. 在「设备」页选择标为 `CAPTURE` 的实体麦克风，设定时长并点「开始输入测试」。
2. 讲话并观察实时电平与峰值是否变化。需要提前结束时点「立即停止」。

### MIDI设备 {#src-experiment-case3-ui-midi-device}

![MIDI设备页面](img3/ui-devices-midi-book.png){width=100% .center .text-flow}

*图26　MIDI设备页面*

1. 把MIDI键盘接到开发板，在「设备」页打开「MIDI」页签，核对设备型号、键数和输入端口。
2. 拔插后刷新设备清单。确认端口可用后，回到「实时演奏」选择该端口试弹。

### 运行环境 {#src-experiment-case3-ui-runtime}

![运行环境页面](img3/ui-devices-runtime-book.png){width=100% .center .text-flow}

*图27　运行环境页面*

1. 打开「运行环境」，确认服务使用 `ascend`，Python版本为3.9.25，运行依赖已找到。
2. 核对OM资产和目标板型。若显示NPU警告，结合模型加载与实际推理结果判断。

### 布局验收场景 {#src-experiment-case3-viewport-matrix}

1. **横向触摸屏和桌面**。检查完整导航及并排区域。触摸屏上实际点按琴键，确认无裁切及滚动冲突。桌面上确认参数区无重叠，Canvas和表格无横向溢出。
2. **平板、窄窗口和手机**。缩窄页面检查控制组换行、次要信息折叠、页签及文字完整、触控间距合适。手机上再确认核心命令可达，安全区正常，页面无横向滚动。

## 检查演奏、变声和音频输出 {#src-experiment-case3-board-evidence}

Case 3已完成人工功能验收。验收项目包括电脑键盘演奏与浏览器出声、MIDI-DDSP渲染与播放、DDSP-VST麦克风变声，均已通过。

### 功能验收顺序 {#src-experiment-case3-acceptance-order}

1. **设备**：确认板端在线、NPU可见、Python使用`ascend`及所需模型已索引。按后续实验选择外设。
2. **实时演奏**：用「电脑键盘」和「当前浏览器」先试奏单音和跨八度音阶。接有触摸屏时，再测试快速点按、多指、延音和移调。
3. **MIDI键盘**：测试力度、重复音、快速音阶、CC64、断开重连和无悬挂音符。
4. **MIDI-DDSP**：选择MIDI，检查声部分离和分配，渲染WAV，切换版本并测试开发板/浏览器播放。
5. **DDSP-VST**：停止钢琴会话，选择实体麦克风与输出位置，点「启动」。安静等待校准，再以独立单音声源测试音色。

真实音频验收至少记录推理耗时、队列延迟、总延迟、PCM非零、削波、capture overflow和playback underrun。仅有HTTP 200不能证明发声正确。

### 实测中容易遇到的问题 {#src-experiment-case3-board-lessons}

- **卷帘有音符，电脑却没声音。** 先确认「音频输出」选的是「当前浏览器」，再检查浏览器标签页是否静音。电脑键盘支持双排和重叠音，可依次按 `M`、`,`、`.`、`/`，一边听B4至E5是否连续发声，一边看卷帘是否同步。这一步把键盘输入和声音输出都检查到了。
- **MIDI渲染结束后，还要确认所选版本能播放。** 两块板都用同一首MIDI生成了12.936秒的WAV。课堂复测时，到「音频库」选刚生成的版本，把「播放位置」设为「当前浏览器」，点击「浏览器播放」后核对声音和卷帘光标。表里的16秒左右是整曲渲染耗时。
- **麦克风有输入，但变声断续或被环境声触发。** 选开发板识别的USB摄像头麦克风，在安静时重新校准输入门，再用稳定单音试听。底噪触发时调高开启门限，轻声被截断时适当调低。双板数字单音测试中，两板估计出的基频中位数同为440.702 Hz，双模型同帧P95均低于20 ms控制周期。课堂复测麦克风、输入门和浏览器出声时，还需要实际试听。
- **转换迟迟没有生成OM。** 先区分外部计时器终止任务和ATC自身报错。若进程因超时退出，结合可用内存和日志判断是否需要延长期限。若ATC已报出具体算子错误，先处理该错误。课堂练习可以直接下载并校验本板的OM。

## 性能评价与故障排查 {#src-experiment-case3-results}

### DDSP-VST板端长稳评价方法 {#src-experiment-case3-measured-results}

为避免把接口连通性、单模型推理或短时运行误写成实时音频性能，本案例采用长时间双工测试评价DDSP-VST Effect。评价协议包括：

- 固定实体音频输入、待测Control OM和实体音频输出；
- 使用独立单音声源，禁止把扬声器到麦克风的声学反馈当作输入；
- 持续至少 `600 s`，状态每 `10 s` 采样一次，处理帧数持续增长；
- 存在非静音输入、非静音输出和有效F0；
- Feature与Control的合计p95小于 `20 ms`，软件总延迟小于 `150 ms`；
- capture overflow、playback underrun、clipped samples均为 `0`，且safety mute未触发。

其中，p95表示采样期间耗时分布的第95百分位数，时间单位均为毫秒。`20 ms` 和 `150 ms` 是本案例的验收阈值，不是未执行测试时的性能结论。

只有同时满足上述条件的报告，才能作为板端性能结论的证据。接口响应、单独的OM冒烟测试或页面截图均不能替代双工长稳评价；未通过的实验也应保留原始指标，以免在事后选择性呈现结果。

### 常见问题 {#src-experiment-case3-troubleshooting}

- **页面正常但无声**。先用扬声器测试确认路由，再查会话、输出设备、系统静音、合成增益、PCM是否非零和underrun。每次只调一处音量。蓝牙无声时检查板端A2DP sink和连接profile。设备中途断开时停止会话，重新枚举后手动选择。
- **DDSP-VST误触发或无输出**。确认选中实体麦克风，在安静时重新校准底噪。误触发时提高开启门限并保留迟滞和保持时间。无输出时查看 `pw_db` 是否超过门限、是否安全静音，以及两个后端是否都为 `acl/om`。
- **按键抖动、漏音或挂音**。快速MIDI抖动时检查重复事件、声部复用、FIFO、underrun及后端16 ms最小发声门。触摸漏音时查多指触控、手势冲突和 `pointerdown/up/cancel`。挂音时先执行 `panic`，再查 `note_off`、CC64和断线后的来源释放。
- **网络、模型或NPU异常**。无IPv4时检查DHCP、网线和地址冲突。模型校验失败时核对版本和清单并重新下载损坏文件。遇到 `Health: Alarm` 时检查设备可见性和实际OM推理，推理失败时保留CANN日志。

若按键指示有变化却没有声音，先播放已知正常的音频确认输出设备和音量，再检查合成程序是否持续产生音频块。若只在连续演奏时断音，比较每个音频块的处理时间和它能播放的时长。

### 开发电脑与板端测试 {#src-experiment-case3-test-matrix}

1. **开发电脑**。用pytest检查MIDI边沿、最小门长、资源冲突、索引重建、模型后端、监视源拒绝、参数和线程清理。用Vitest检查React的加载、不可用、运行、故障、安全静音、触摸和中文音色。用Playwright检查不同视口、导航、输入切换、快速触摸、Canvas非空且无横向溢出，以及MIDI-DDSP单卷帘。
2. **开发板**。用PyACL和参考NPZ核对张量名称、形状和类型，测量1,000/10,000帧的精度和 P95/P99，并检查 NaN/Inf。真实双工和听音检查PCM非零、路由、总延迟、overflow、underrun、clipping及设备断开。

本地测试不得运行PyACL、ATC、OM推理或 `npu-smi`；这些结果必须来自真实Ascend 310B。

### 扩展实验：在开发电脑修改并测试前端 {#src-experiment-case3-local-setup}

```powershell
# 从 Ascend310B 仓库根目录执行
cd samples\case3
python -m pip install -r requirements.txt
python -m pytest -q

cd webui
npm ci
npm run test
npm run build
npm run test:e2e
```

各npm命令的职责不同：

1. 首次准备环境、缺少 `node_modules` 或锁文件变化后，用 `npm ci` 按锁文件安装依赖。
2. 修改前端逻辑、组件或相关样式后，用 `npm run test` 跑Vitest。前端源码变化后执行 `npm run build`，完成TypeScript检查并生成部署用的 `webui/dist`。
3. 发布前，或工作流、响应式布局、Canvas有变化时，运行 `npm run test:e2e` 检查生产页面。

开发板不安装Node或npm，也不运行Vite生产服务器。它只接收开发电脑生成的 `webui/dist/`。

### 模型准备与转换检查 {#src-experiment-case3-prepare-models}

Piano-DDSP使用作者训练并验证的ONNX。MIDI-DDSP和DDSP-VST使用从上游TFLite转换并做过数值对照的ONNX。运行ATC前，核对模型版本、输入输出张量和参考结果，确认三者属于同一个模型和音色。

ONNX转换和PyACL推理在开发板上完成。用同一段输入依次比较参考模型与OM的控制量，再用相同的合成参数试听输出。这样可以把网络预测的差异和合成阶段的差异分开。

## 系统分层、总结与参考资料 {#src-experiment-case3-code-and-references}

### 软件分层 {#src-experiment-case3-directory-tree}

交互层展示演奏、渲染、变声和设备状态，只提交用户操作。服务与协调层校验请求、管理作业、同步事件并分配共享资源。神经推理层维护张量和循环状态，调用OM生成控制量。信号处理层据此完成谐波、噪声、混响、重采样、缓冲和设备输出。实验记录层关联输入、配置、音频产物与评价结果，独立于实时控制路径。

这种分层对应不同的时间尺度：交互事件要求及时响应，神经控制按固定帧率递推，音频设备持续消费采样块，离线作业则以完整乐曲为单位。将这些时间尺度分离，是在同一设备上维持实时性与可复现性的基础。

### 浏览器与后端如何交换数据 {#src-experiment-case3-module-map}

系统的数据流遵循单向责任关系：浏览器表达操作意图，后端确定模型与设备资源，OM预测低维声学控制量，CPU DSP将控制量转换为波形，实验记录层保存可复核的输入与结果。状态流则沿相反方向返回：音频线程和模型运行时产生指标，服务端汇总为快照与事件，界面据此更新显示。

这一边界有两个方法论意义。其一，模型推理耗时与端到端音频延迟可以分别测量，避免把缓冲或无线传输延迟归因于NPU；其二，界面刷新、设备切换和文件索引不会直接改变正在执行的神经状态，从而降低交互层扰动实时链路的风险。

### 从单音到连续演奏的练习 {#src-experiment-case3-further-reading}

先固定音色、力度和输出设备，弹奏一个持续音。观察按键状态、控制量更新和声音起止是否对应。

再保持音符不变，只切换音色。若控制量已经变化而音色没有改变，检查合成端是否使用了新参数。

最后连续弹奏多个音符。若单音播放正常而连续演奏有断续，记录发生断续时的缓冲区状态和单次推理耗时，判断延迟积累在哪一步。

### 总结 {#src-experiment-case3-summary}

Piano-DDSP基于PyTorch和MAESTRO数据训练，以显式循环状态支持低延迟复音；MIDI-DDSP与DDSP-VST从Google的TFLite模型迁移到ONNX和OM，保留上下文与逐帧状态。三者都由神经网络预测控制量、宿主DSP生成波形，分别处理复音演奏、完整乐曲和实时单音转换。

声音异常时，先以固定输入核对模型输出，再检查NPU耗时、CPU音频缓冲和输出位置，最后通过实际演奏或麦克风试听验证。

<a id="src-experiment-case3-references"></a>

[ref-ddsp-paper]: https://arxiv.org/abs/2001.04643 "DDSP: Differentiable Digital Signal Processing"
[ref-ddsp-repo]: https://github.com/magenta/ddsp "Magenta DDSP official repository"
[ref-midi-ddsp-paper]: https://openreview.net/forum?id=UseMOjWENv "MIDI-DDSP: Detailed Control of Musical Performance via Hierarchical Modeling"
[ref-midi-ddsp-repo]: https://github.com/magenta/midi-ddsp "Magenta MIDI-DDSP official repository"
[ref-ddsp-vst]: https://github.com/magenta/ddsp-vst "DDSP-VST upstream repository"
[ref-piano-ddsp]: https://github.com/lrenault/ddsp-piano "DDSP-Piano upstream repository"
[ref-piano-pytorch]: https://github.com/zhouxzh/piano-ddsp-pytorch/tree/main "Piano-DDSP PyTorch training and ONNX export"
[ref-maestro]: https://magenta.withgoogle.com/datasets/maestro "MAESTRO paired piano audio and MIDI dataset"
[ref-hf-models]: https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case3 "Piano-DDSP model repository"
[ref-onnx]: https://onnx.ai/onnx/ "ONNX official documentation"
[ref-ascend]: https://www.hiascend.com/document "Ascend CANN official documentation"
[ref-orange-pi]: https://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-AIpro%288-12t%29.html "Orange Pi AIpro product page"
