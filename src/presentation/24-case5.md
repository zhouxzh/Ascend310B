---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "案例 5：智能数据采集分析仪"
---

<!-- _class: cover -->

# 案例 5：智能数据采集分析仪

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从采样窗口到 NPU 输出



<!--
先完成 Hantek 的采集、频谱和会话复核，再用 RTL-SDR 扩展到复数 IQ 和时频检测。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**方波采集任务**" -->

## 从 CAL 方波做完一次可复核的采集

1. 准备开发板，用 PulseView 确认 Hantek 的 CAL 方波。
2. 下载并验证本板的固定 DFT OM，在仪表盘观察频谱。
3. 停止采集，从一条分析记录找回原始窗口。
4. 扩展到 RTL-SDR，比较双板推理耗时，校验模型并复核采集结果。


<!--
没有接收机也可以下载两档模型到各自的目录，核对文件。真实采集需要接收机和天线。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**示波器准备与接线**" -->

<!-- _class: section -->

# 01

## Hantek 采集、OM 频谱与会话复核

<!-- 从准备开发板开始，到找回生成频谱的原始窗口为止。 -->

---

## 先检查开发板上的 CANN 和 Python 环境

在开发板进入 `~/Ascend310B/samples/case5`，确认 `scripts/download_models.py` 存在。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -m pip install -r requirements-board.txt
command -v atc
python -c 'import numpy, onnx, onnxruntime, acl; print(acl.__file__)'
```

看到 ATC 路径且导入成功后，沿用这个终端。


<!--
提前备好 PulseView、libsigrok-dev、sigrok-cli、gcc 和 pkg-config。选用教材发布版源码，保留 samples 目录层级。
-->

---

## 按算力下载 Hantek 频谱模型

程序读取芯片型号，8T 和 20T 使用各自的 OM。

```bash
cd ~/Ascend310B/samples/case5
export CASE5_ROOT="$PWD"
python scripts/download_models.py
python scripts/download_models.py --check
```

离线复核应显示本板算力和已校验的 2 个文件，分别为 ONNX 和 OM。

默认从 HF Mirror 下载。若镜像尚未同步，执行下面的命令后重新下载。

```bash
export HF_ENDPOINT=https://huggingface.co
```


<!--
下载脚本固定到 HF 提交 b1a498e2af91da8e44aec6e7569d3c5ac743190f。默认从 HF Mirror 下载，镜像未同步时设置 export HF_ENDPOINT=https://huggingface.co 后重试。先验证清单，再检查每个文件的长度和 SHA-256。--check 不联网。只做 CAL 和频谱实验不必下载 TorchSig。
-->

---

<!-- _class: visual -->

## CH1 只接低压 CAL 输出

<figure><img src="../experiment/img5/hardware-connections-textbook.png" alt="教材图 1：Hantek 与 RTL-SDR 的硬件连接及安全边界" style="width:100%;max-height:490px"></figure>


<!--
6022BE 双通道共地，输入非隔离。核心实验只把 CH1 接到低压 CAL。未确认量程、接地和隔离前禁止接入市电。CAL 用于检查采集连通；Little Bee B1 的 CH2 幅相需要另行标定。每台 USB 设备同一时间由一个程序使用。
-->

---

<!-- _class: visual -->

## 先用 PulseView 观察 CAL 方波

1. 在已激活`ascend`的板端样例目录运行USB诊断，确认设备已识别且当前用户可访问。若显示`writable=False`，先检查udev权限。
2. 将CH1探头接到6022BE的低压`CAL`输出。在PulseView选择Hantek 6022BE、1 MHz和10 k samples。
3. 预期看到CAL方波。看到后退出PulseView和`sigrok-cli`，释放USB设备，再打开仪表盘。

```bash
python -m time_frequency_dashboard.acquisition.usb_diagnostics
```

保留USB标识、访问状态和方波截图，用来核对设备、驱动和探头。


<!--
如果其他程序已退出但设备仍处于fx2lafw固件状态，按正文拔插设备后再启动sigrok会话。此时还没有运行OM。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**采样窗口与频谱计算**" -->

<!-- _class: visual -->

## 连续的 10,000 点组成一个分析窗口

<figure><img src="../experiment/img5/hantek-acquisition-textbook.png" alt="Hantek桥接帧到固定分析窗口" style="width:100%;max-height:490px"></figure>


<!--
以 1 MS/s 采样，10,000 点覆盖 10 ms，频点间隔为 100 Hz。
序号、时间或采样率不连续时丢弃未完成窗口。
分析队列容量为 2，满时丢弃最旧任务并记录。
原始帧、索引、分析结果和摘要分别落盘。
宁可丢掉跨缺口的半个窗口，也不能把不连续样本拼成正常频谱。桥序号连续只证明用户态链路，不证明ADC绝对无间隙。
-->

---

## 把 10 000 个采样点换成频率刻度

采样率为 1 MS/s，一个窗口有 10 000 点。窗口持续 10 ms，频率间隔为 1 000 000 ÷ 10 000 = **100 Hz**。

| 频点编号 | 0 | 1 | 10 | 200 |
|---|---:|---:|---:|---:|
| 对应频率 | 直流 | 100 Hz | 1 kHz | 20 kHz |

包含两端共 201 个频点。若窗口点数加倍，频率间隔减半，等齐一个窗口的时间也会加倍。

> 界面显示回调吞吐只有 0.993 MS/s，应据此重画频率轴吗？

<!-- 频率轴按硬件实际采样率计算。改变点数还会改变固定 DFT 模型的输入形状。 -->

---

## 波形叠加直流偏置后，哪几个量会变？

取四个电压读数 1、3、1、3 V。均值为 2 V，峰峰值为 2 V。

<div class="split lesson"><div><h3>原始有效值</h3><p>四个平方值的平均为 5，开平方得到约 2.24 V。</p></div><div><h3>交流有效值</h3><p>每项减去均值，得到 −1、1、−1、1 V。有效值为 1 V。</p></div></div>

Hantek 的频谱分析先去直流，再用 Hann 窗减小频谱泄漏。原始统计量保留偏置。

<!-- RTL-SDR 检测模型使用约定的 Blackman 窗。两条路径的预处理不能任意互换。 -->

---

<!-- _class: visual -->

## 固定 DFT OM 生成两通道功率谱

<figure><img src="../experiment/img5/hantek-om-textbook.png" alt="Hantek固定DFT从ONNX到OM" style="width:100%;max-height:490px"></figure>


<!--
CPU 按通道去直流，NPU 执行固定 Hann 窗 DFT。
输入 `[1,2,10000]`，输出 `[1,2,201,1]` 线性功率。
界面再转成相对 `1 V²` 的未校准 dB。
OM 失败显示 `NPU unavailable`，不使用 CPU FFT。
依次检查 ONNX 生成、ATC 转换和真实 OM 输出。
-->

---

## 编译采集桥并验证板端 OM

```bash
bash scripts/build_sigrok_capture_bridge.sh
python -m time_frequency_dashboard.model.verify_npu_model
```

下载校验只确认文件完整。现在让 NPU 处理同一个测试窗口，检查输出形状、数值是否有限，以及与 ONNX 参考结果的误差。


<!--
退出 PulseView 和 sigrok-cli 后再启动仪表盘。已下载的 OM 可直接验证。练习 ATC 时另用独立副本，避免覆盖已校验文件。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**波形观察与结果核对**" -->

## 点「连接」看波形，再切到「频谱与瀑布」

```bash
bash scripts/run_dashboard.sh --sigrok-bridge build/sigrok_capture_bridge
```

1. 在 Hantek 工作区点「连接」，观察 CH1 的 CAL 方波。
2. 打开「频谱与瀑布」，确认顶部显示 `NPU (Ascend 310B)`，找出约 1 kHz 的基频。
3. 记下底部「会话」路径，点「停止」，等写入结束。


<!--
出现 NPU unavailable 时检查上一页的 OM 验证输出。频谱显示相对 1 V² 的未校准功率。
-->

---

<!-- _class: screenshot -->

## 8T 实测中的 CAL 波形与 NPU 状态

![Hantek CAL 波形和 NPU 状态](screenshots/cases/historical/case5-hantek-dashboard-1920x1010.png)

CH1 显示 CAL 方波，绿色状态块显示实际 NPU 后端。


<!--
历史 8T 实测截图已裁去顶部环境条和底部系统条。登记见 https://github.com/zhouxzh/Ascend310B/blob/main/src/presentation/screenshots/historical-derivations.json 。切换到频谱与瀑布后的同会话截图见教程图 7。
-->

---

## 停止采集后，从一条结果找回原始帧

1. 打开会话目录，从 `analysis.jsonl` 读出 `first_sequence` 和 `last_sequence`。
2. 从 `raw_index.jsonl` 查到块文件和字节偏移，定位 `raw_XXXX.c5raw` 中的原始帧。
3. 在 `manifest.json` 核对采样率、探头倍率和模型，再用 `summary.json` 检查存储丢帧和写入错误。


<!--
会话保存 OM 的线性功率。dB 和色标是显示设置，复核时以线性功率为准。
-->

---

<!-- _class: visual -->

## 用帧序号把频谱结果与原始会话对应起来

<figure><img src="../experiment/img5/session-trace-flow.png" alt="Hantek 分析记录经帧索引定位原始块" style="width:100%;max-height:510px"></figure>


<!--
让学生用刚才写入的会话走一遍流程，再核对配置和摘要。 -->

---

## Hantek 有效采样率随请求值变化

| 请求采样率 | 单通道有效速率 | 双通道每通道有效速率 |
| ---: | ---: | ---: |
| 1 MS/s | 0.993 MS/s | 0.991 MS/s |
| 8 MS/s | 7.769 MS/s | 7.635 MS/s |
| 16 MS/s | 15.169 MS/s | 14.742 MS/s |
| 24 MS/s | 20.843 MS/s | 20.011 MS/s |

以上为主机采集回调吞吐量。课堂实验的频率轴按驱动读回的 1 MS/s 计算。


<!--
该测量只统计 libsigrok 收到的样本。30 和 48 MS/s 的请求没有继续提高有效速率。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**无线信号与时频图**" -->

<!-- _class: section -->

# 02

## RTL-SDR 与实时链路

<!-- 完成 Hantek 后接入 RTL-SDR，说明 IQ 如何生成时频图，再操作校验和短跑。 -->

---

## 接上天线后，先区分 I 和 Q

1. 停止 Hantek 会话，连接 RTL-SDR 和天线，确认其他接收程序已退出。
2. 确认扩展实验所需的 `rtl-sdr` 和 `libfftw3-single3` 已就绪。
3. I 和 Q 组成一个复样本。以 2.048 MS/s 采集时，频谱覆盖中心频率两侧。


<!--
Hantek 每通道收到实值波形，RTL-SDR 每个样本是一对 I/Q。完整时频图的坐标由采样率、中心频率和窗口长度决定。
-->

---

<!-- _class: visual -->
## 时频像素必须绑定物理坐标

<figure><img src="../experiment/img5/iq-to-spectrogram-mapping-textbook.png" alt="RTL-SDR IQ到1024乘1024时频图的映射" style="width:100%;max-height:402px"></figure>

在 2.048 MS/s 下，1024 点一行覆盖 0.5 ms，完整 1024 行覆盖 0.512 s；每个频率 bin 为 2 kHz。


<!--
这张图把像素坐标与窗长、采样率绑定。学生先要指出时间轴和频率轴分别从哪里来，不能把热力图颜色直接当作绝对功率。
-->

---

<!-- _class: center -->

## 检测框横跨 256 个像素，信号持续多久？

<div class="split lesson"><div><h3>把像素换成时间</h3><p>1024 列覆盖 0.512 秒，每列代表 0.5 ms。</p><p>若左右边界为 128 和 384，持续时间为 128 ms。</p></div><div><h3>把行号换成频率</h3><p>每行间隔 2 kHz。</p><p>图像纵轴向下，读频率时要核对翻转方向和中心频率。</p></div></div>

> 两幅图里同一个信号一样亮，就能说接收功率相同吗？


<!--
不能。时频图逐幅归一化，天线、增益与频率偏差还需独立校准。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**信号检测与解码**" -->

<!-- _class: visual -->

## YOLO11s 输出候选区域，不直接输出调制类别

<figure><img src="../experiment/img5/yolo11s-architecture-textbook.png" alt="YOLO11s时频目标检测网络结构" style="width:100%;max-height:510px"></figure>


<!--
Backbone 提取多尺度时频特征。
FPN/PAN 融合深浅层语义与定位信息。
三尺度 Detect Head 共产生 21,504 个候选位置。
`[1,55,21504]` 是 4 个框参数加 51 个评分通道。
张量形状解释输出布局，不解释类别语义。当前权重采用single_cls=True，不能声称已训练成51类调制识别器。
-->

---

<!-- _class: visual -->

## 从候选框找回信号出现的时间和频带

<figure><img src="../experiment/img5/yolo-detection-decode-flow-textbook.png" alt="YOLO11输出张量到时频检测事件的解码流程" style="width:100%;max-height:490px"></figure>


<!--
CPU 将输出转成候选行并解码框坐标。
阈值筛选后执行 NMS，再映射到时间与频率。
每个框取 51 个通道的最高分，全部候选统一做 NMS。界面和记录中只显示信号候选区域。
当前单类监督权重不能被软件标签表扩写成多类模型。无标签空口数据只能评价链路，不能给出检测准确率。
-->

---

<!-- _class: visual -->

## 一个窗口的推理能在 512 ms 内完成吗？

<figure><img src="../experiment/img5/torchsig-latency.png" alt="TorchSig YOLO11s 双板 CPU 与 NPU 单窗口耗时中位数及 NPU P95" style="width:100%;max-height:420px"></figure>

两块板的 NPU 推理 P95 均低于窗口时长。采集时还要检查排队和丢批。


<!--
两块板使用相同固定输入，各后端预热 50 次、计时 300 次。左图中 8T、20T 的 CPU 中位数分别为 2198.99 和 3045.54 ms，NPU 分别为 470.94 和 395.39 ms。右图的 NPU P95 分别为 471.36 和 396.06 ms。计时包括传输和输出复制，不包括射频采集、时频图生成或显示。另以三组固定输入各重复推理 10 次，组内输出逐位一致，均为有限值。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**接收机部署与采集**" -->

<!-- _class: visual -->

## RTL-SDR：CPU 生成时频图，NPU 检测

<figure><img src="../experiment/img5/rtl-service-flow-textbook.png" alt="RTL-SDR从CU8到OM检测与会话记录" style="width:100%;max-height:490px"></figure>


<!--
CPU 归档 CU8，并用 FFTW 生成 Blackman 时频图。
输入 `[1,3,1024,1024]`，NPU 执行 YOLO11s。
NPU 输出框和评分，CPU 完成解码与 NMS。
推理队列默认容量 4，丢弃最旧批次并记录。
CPU生成的是模型输入而非NPU FFT。卷积、特征融合和检测头由OM执行，CPU不能替代这三层。
-->

---

## 按算力下载 TorchSig 检测模型

在同一终端继续，读取下载脚本记录的算力。

```bash
TIER=$(cat models/.active-tier)
python scripts/download_models.py --profile torchsig
python scripts/download_models.py --profile torchsig --check
```

校验通过后检查本板 OM 和验证记录。

```bash
ls "models/om/$TIER/torchsig"
```

两块板共用 ONNX。OM 和精度配置随算力变化，不能混用。


<!--
在 samples/case5 执行。脚本先核对固定版本的 SHA256SUMS，再检查 ONNX、OM、精度配置、验证清单和重复推理记录。两板共用 ONNX，OM 和精度配置按算力选择。若校验失败，先核对目录和算力，不覆盖原文件。
-->

---

## 启动前指定本板的验证清单

```bash
DIR="$PWD/models/om/$TIER/torchsig"
NAME=torchsig_yolo11_b1_mix_headkeep.accepted_v3.manifest.json
export CASE5_RTL_MANIFEST="$DIR/$NAME"
(cd "$DIR" && sha256sum -c SHA256SUMS)
```

1. 核对五行 `OK`。清单与 ONNX、OM 放在同一目录。
2. 用教材的启动前检查核对模型版本、文件摘要和已有的推理验证记录。
3. 若校验失败，先查 `TIER` 和目录。保留原文件，在干净的项目副本中重新下载。


<!--
先用下载脚本的 --check 核实清单本身，再用 sha256sum 交叉检查。验证清单记录了 ONNX 和 OM 的数值比较与 NPU P95，启动前读取的是已有记录。教材完整命令块会在显示“模型版本、ONNX 和 OM 校验通过”后自动启动采集，不要重复启动。
-->

---

## 接好天线后做一次 10 秒短跑

下面是教材命令的采集部分。若已执行完整命令，直接观察结果。

```bash
bash scripts/run_rtl_sdr_npu_inference.sh \
  --source rtl --manifest "$CASE5_RTL_MANIFEST" \
  --center-frequency 100000000 --gain-db 40.2 \
  --rf-input-context antenna_connected --duration-seconds 10
```

预计 20 个完整窗口，共 10.240 s。记录输出的 `inference.jsonl` 路径。


<!--
使用受控线缆时设为 lab_cabled。短跑结束后，检查后端、批次数、丢批和后采集处理时间。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**检测结果与采样时间**" -->

## 怎样把一条检测结果对应到原始采样？

1. 用教材中的 `rtl_sdr_run_report` 命令读取本次 `inference.jsonl`。
2. 核对 CU8 大小与 SHA-256，并确认 metadata、各批及 footer 均记录 `NPU (Ascend 310B)`。
3. 核对生产与完成批数、丢批数和 `post_capture_pipeline_max_ms`。后采集处理预算是 512 ms。


<!--
复核生成 qc_summary.json，不会重新采集或运行推理。端到端时延包含采集窗口，应与后采集处理时间分别阅读。
-->

---

## 不用重新采集，怎样复核一段无线信号？

在案例目录执行，输入本次生成的 inference.jsonl 路径。输出文件要使用新名称。

```bash
read -r -p 'inference.jsonl 路径：' report
python -m time_frequency_dashboard.rtl_sdr_run_report \
  --inference-jsonl "$report" \
  --output "$(dirname "$report")/qc_summary.json"
```

核对原始 CU8 的长度与摘要，再读 I/Q 偏置、削顶率和各阶段延迟。复核已有记录时无需再次启动接收机。

<!-- 先确认目标文件尚不存在。要求学生从报告里指出原始文件完整性和计算速度分别由哪些字段说明。 -->

---

## 为什么申请采集 10 秒，实际会得到 20 批？

| 8T 天线采集 | 实测 |
| --- | ---: |
| 完成 / 计划批数 | 20 / 20 |
| 推理队列丢批 | 0 |
| 端到端 P95 | 902.59 ms |

每批覆盖 0.512 秒。19 批只有 9.728 秒，20 批才覆盖 10.24 秒。


<!--
中心频率 100 MHz、采样率 2.048 MS/s、手动增益 40.2 dB，已接天线。这里的 P95 来自同一 CU8/JSONL 的只读复核，不能和后采集时间直接比较。当前无独立标注，无法据此计算检测准确率。
-->

---

## 早期模型连续采集时，处理能否跟上？

| 连续运行指标 | 实测 |
| --- | ---: |
| 运行时间 | 600.145 s |
| 完成 / 计划批数 | 1,170 / 1,170 |
| 推理队列丢批 | 0 |
| 后采集流水线 P95 / 最大值 | 255.858 / 282.768 ms |
| 主机至主机 NPU 调用 P95 | 139.881 ms |
| FFTW 预处理 P95 | 79.410 ms |

这次采集用的是早期 OM。新版双板测试只测模型调用，不能沿用这里的零丢批结论。


<!--
计时从主机收到完整 IQ 批次开始。NPU 调用含张量准备、主机与设备传输、OM 执行和输出复制。其余分位数与 CU8 归档大小见教程表 9。
-->

---

<!-- header: "案例 5：智能数据采集分析仪　›　**单音测试与结果复核**" -->

<!-- _class: center -->

## 先用已知单音检查 RTL-IQ 频谱

在板端案例目录加载 ascend 和 CANN 环境。先检查本板模型，再转换并验证。

```bash
python scripts/download_models.py --check
python -m time_frequency_dashboard.model.prepare_rtl_iq_model
python -m time_frequency_dashboard.model.verify_rtl_iq_model
```

- 脚本自动识别 8T 或 20T。指定 --soc-version 时，型号必须与板端一致。
- 双板测试中，两处峰值分别为 +128 kHz 和 −352 kHz。这里检查的是数字信号，经射频接收的信号还会受到天线和环境影响。


<!--
用已知频率与谱峰位置对照，再核对频率轴的方向。
-->

---

## 同一份 IQ 的固定 DFT 延迟比较

| 实现 | P50 | P95 |
| --- | ---: | ---: |
| ARM FFTW3 | 0.136 ms | 0.141 ms |
| NumPy FFT | 1.208 ms | 1.270 ms |
| Ascend OM | 1.618 ms | 1.641 ms |
| CPU 稠密 DFT | 6.168 ms | 6.421 ms |

Ascend OM 快于同算法的 CPU 稠密 DFT，本次用时最短的是 ARM FFTW3。


<!--
这是 1024 点、batch 16 的固定复数 DFT 教学习题数据，50 次预热、300 次重复。OM 计时含数据传输。
-->

---

## 课堂检查：从结果找回这次运行的输入

- Hantek：展示 CAL 方波、NPU 频谱，并从一条分析结果定位原始帧。
- RTL-SDR：核对本板模型与验证清单，检查一次短跑的后端、批数与丢批。
- 解释 512 ms 比较的是哪段处理时间，说明哪些结论还需要标注和校准。


<!--
只完成 Hantek 的同学也可提交完整的核心实验会话。
-->
