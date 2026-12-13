# 已发布模型下载与 Ascend OM 部署

> 本文档中的命令默认从 `case3` 仓库根目录执行。[返回文档索引](README.md)。

`tools/convert_onnx_to_om.sh` 用于在 Ascend 310B 开发板上调用 ATC，把 ONNX
模型转换为 OM，并分析本次 ATC 输出和 CANN 日志中是否存在不支持算子、解析器
未注册或 kernel 选择失败等问题。ATC 属于设备端工具，不要在普通开发电脑上运行。

## 获取已发布模型

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case3`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/d1e5ed882b5908bd5ebfe7048bc22b36fc66c910/cases/case03)固定到 `d1e5ed882b5908bd5ebfe7048bc22b36fc66c910`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 3 --tier "$TIER" --output models
python ../download_case_models.py --case 3 --tier "$TIER" --output models --check
```

Piano-DDSP 的四份验证记录随对应算力的模型一起下载。脚本按清单中的 `runtime_path` 放置文件，并核对每份记录与模型包内的 SHA-256 是否一致。DDSP-VST 的校验表由已验证的 OM 清单生成。

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。

脚本恢复 Piano-DDSP、MIDI-DDSP 和 DDSP-VST 的模型目录。前端和 Python 程序来自同一份教材源码。

## 工作台版本化部署

### 8T 版本化部署与启动

课堂使用已准备的版本化发行目录。部署新版本时，先从公开仓库取得课程指定的固定提交，在开发电脑构建`webui/dist`。板端发行目录采用以下结构，`<板型>`填写`8t`或`20t`，`<发行ID>`由教师提供。

```text
/home/HwHiAiUser/Documents/Ascend310/deployments/case3/<板型>/<发行ID>/
```

在开发板终端设置课程提供的40位Git提交和版本化发行目录。以下以8T为例，目录必须是尚未使用的新版本。

```bash
SOURCE_COMMIT='<课程提供的40位Git提交>'
RELEASE_ROOT='/home/HwHiAiUser/Documents/Ascend310/deployments/case3/8t/<发行ID>'
(
  set -e
  [[ "$SOURCE_COMMIT" =~ ^[0-9a-f]{40}$ ]]
  [[ "$RELEASE_ROOT" =~ ^/home/HwHiAiUser/Documents/Ascend310/deployments/case3/(8t|20t)/[[:alnum:]][[:alnum:]._-]*$ ]]
  test "$(realpath -m "$RELEASE_ROOT")" = "$RELEASE_ROOT"
  mkdir -p "$(dirname "$RELEASE_ROOT")"
  mkdir "$RELEASE_ROOT"
  git -C "$RELEASE_ROOT" init
  git -C "$RELEASE_ROOT" remote add origin https://github.com/zhouxzh/Ascend310B.git
  git -C "$RELEASE_ROOT" sparse-checkout set samples/case3
  git -C "$RELEASE_ROOT" fetch --depth=1 --filter=blob:none origin "$SOURCE_COMMIT"
  git -C "$RELEASE_ROOT" checkout --detach FETCH_HEAD
  test "$(git -C "$RELEASE_ROOT" rev-parse HEAD)" = "$SOURCE_COMMIT"
)
```

在开发电脑用同一提交生成`webui/dist`，把整个`dist`复制到板端发行目录下的`samples/case3/webui/`，检查`dist/index.html`存在。模型从固定的Hugging Face revision获取。310B4使用`case3-runtime-v1.0.1`资产包内的`ascend310b4-runtime-v1.0.1`目录，在该目录运行`sha256sum -c SHA256SUMS`。全部通过后，将其中的`models/`叠加到发行目录下的`samples/case3/models/`。20T 板请使用下面的原生包部署步骤。

当前`tools/deploy_midi_ddsp_webui.ps1`仅接受旧的`Documents/case3`路径，并从本地工作区同步模型。使用下列版本化目录流程时，无需调用该脚本。

在开发板上进入包含`scripts/run_webui.py`的实际工作台目录。若发行目录保留了仓库结构，则工作台目录为该发行目录下的`samples/case3`。在同一个终端执行：

```bash
cd "$RELEASE_ROOT/samples/case3"
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python ../download_case_models.py --case 3 --tier 8T --output models
python ../download_case_models.py --case 3 --tier 8T --output models --check
python -m pip install -r requirements.txt
python -m pytest -q
python scripts/check_webui_env.py
python scripts/run_webui.py
```

服务启动后检查本机页面和状态接口：

```bash
curl -fsS http://127.0.0.1:8765/
curl -fsS http://127.0.0.1:8765/api/v1/status
```

保留启动终端。在电脑浏览器打开启动日志中的局域网地址，端口为`8765`。看到四个工作区后，先完成「电脑键盘」的单音试奏。服务仅在受信局域网内使用。

### 20T 原生包下载、校验与部署

先在开发电脑用同一源码提交生成前端。下列命令在 20T 板上执行，使用全新的发行目录。

```bash
set -e
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
PROJECT_ROOT=/home/HwHiAiUser/Documents/Ascend310
SOURCE_COMMIT='<包含统一下载脚本的40位Git提交>'
[[ "$SOURCE_COMMIT" =~ ^[0-9a-f]{40}$ ]]
RELEASE_ROOT="$PROJECT_ROOT/deployments/case3/20t/${SOURCE_COMMIT:0:10}-hf-d1e5ed88"
test "$(realpath -m "$RELEASE_ROOT")" = "$RELEASE_ROOT"
mkdir -p "$(dirname "$RELEASE_ROOT")"
mkdir "$RELEASE_ROOT"
git -C "$RELEASE_ROOT" init
git -C "$RELEASE_ROOT" sparse-checkout set samples/case3
git -C "$RELEASE_ROOT" fetch --depth=1 --filter=blob:none \
  https://github.com/zhouxzh/Ascend310B.git "$SOURCE_COMMIT"
git -C "$RELEASE_ROOT" checkout --detach FETCH_HEAD
test "$(git -C "$RELEASE_ROOT" rev-parse HEAD)" = "$SOURCE_COMMIT"
CASE_DIR="$RELEASE_ROOT/samples/case3"
cd "$CASE_DIR"
python ../download_case_models.py --case 3 --tier 20T --output models
python ../download_case_models.py --case 3 --tier 20T --output models --check
# 此处将同一源码提交构建的 webui/dist 放到新发行目录，再继续。
test -s "$CASE_DIR/webui/dist/index.html"
cd "$CASE_DIR"
export PYTHONNOUSERSITE=1 CASE3_MODEL_SOC=Ascend310B1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -m pip install -r requirements.txt
python -c 'import acl; print(acl.__file__)'
python tools/create_test_midi.py --output midi/ddsp-test.mid
python scripts/run_webui.py
```

另开终端，检查模型目录和运行状态。Piano-DDSP 目录应显示原生模型包，DDSP-VST 目录应显示 Feature 可用及11种 Control 音色。

```bash
curl -fsS http://127.0.0.1:8765/api/v1/status
curl -fsS http://127.0.0.1:8765/api/v1/realtime/catalog
curl -fsS http://127.0.0.1:8765/api/v1/catalog
curl -fsS http://127.0.0.1:8765/api/v1/ddsp-vst-effect/catalog
```

## DDSP-VST Effect Feature OM

Effect 使用独立的音频特征模型，运行时路径为
`models/om/ddsp_vst_feature_mixed_float16.om`，SHA256 为
`a1973830eca98111642dcb331e0a1a163f7a664d871e6d15f40fdc70f9b98db4`。其张量契约固定为：

```text
audio float32[1024]
f0_scaled, pw_scaled, f0_hz, pw_db float32[1]
sample_rate=16000, hop_size=320
```

来源是 `magenta/ddsp-vst` 提交
`f2996e97f9469f3956a6b8e9d2d9b50b6555e1e9` 的
`extract_features_micro.tflite`，源 SHA256 为
`98ade06772f9ca6ac64789fd843f14aeddf709084bbc76f060761b141837d0a2`。
TFLite 到静态 ONNX 的一次性转换在开发电脑的个人
`convert-tensorflow-to-onnx` Skill 和 `sci-agent` 环境中完成，不属于 case3 运行依赖；
开发板只接收验证后的 ONNX 并使用已有 ATC 生成 OM，不安装 TensorFlow、ONNX Runtime
或其他转换包。

板端 CANN 8.0.0、`Ascend310B4` 的 1,000 帧实测中，`mixed_float16` 的 Feature p95 为
`10.207 ms`，与 Violin Control 合计 p95 为 `11.321 ms`；`f0_hz` 最大绝对误差为
`0.141 Hz`，`pw_db` 为 `5.73e-6 dB`。`force_fp16` 虽满足延迟要求，但产生约 `30 dB`
的 `pw_db` 最大误差，因此已拒绝。运行时 manifest 只登记通过的 mixed OM。

本地 `models/ddsp_vst_effect/release-v1.0.0/` 已包含完整 SHA256 清单、许可证、ATC 日志和
两种精度报告。当前 Hugging Face 上传仍等待本机完成认证；在上传成功并取得不可变 revision
前，不得将该本地目录写成已发布 release，也不得用分支名代替固定 revision。

脚本默认激活板端统一 Conda 环境 `ascend`，设置 `PYTHONNOUSERSITE=1`，再加载现有 CANN 环境，不安装额外依赖。需要显式测试其他已审核环境时，可用 `CONDA_ENV=<name>` 覆盖；不能把 `base` 当作默认回退。当前 Orange Pi AI Pro 20T 上 `npu-smi info` 报告的芯片为 `310B1`，因此默认使用：

```text
soc_version=Ascend310B1
```

### 20T 原生 OM 转换超时复查

首次对 `Ascend310B1` 转换时，DDSP-VST Feature 的 ATC 进程在 120 秒被外层时限终止。复查使用同一份校验通过的 Feature ONNX、CANN 8.0.0 和 `mixed_float16`，放宽运行时限后，ATC 在 4 分 19 秒正常结束，退出码为 0。该原生 OM 能通过 PyACL 运行，输入 440 Hz 数字单音得到约 440.714 Hz 的基频估计。这项记录覆盖 Feature 单模型转换与推理初检。日志和初检输出保留在 20T 板的 `workspaces/case3/dual-board-20261211/native-310b1/`。

20T 在 CANN 8.0.0 下以 `Ascend310B1` 为 ATC 目标，生成 24 个原生 OM。Piano-DDSP 的 4 个 FP32 模型各通过 10,000 帧数值对照；MIDI-DDSP 的 8 个静态单声部组件完成整曲渲染；DDSP-VST 的 1 个 Feature 和 11 个混合精度 Control 完成板端推理检查。耗时最长的 MIDI 基频解码组件在 15 分 4 秒生成 OM。校验通过后，20T 服务从 `84d121d-310b1-native-debug` 启动。

8T 原始报告保存在板端 `workspaces/case3/dual-board-20261211/native-comparison-8t/`。20T 部署后的原始报告保存在该版本的 `samples/case3/reports/native/`。

## 转换小提琴模型

在开发板的 case3 目录中运行：

```bash
cd ~/Documents/case3
bash tools/convert_onnx_to_om.sh
```

默认输入模型和固定输入形状为：

```text
model=models/ddsp_vst/Violin.onnx
state:512;f0_scaled:1;pw_scaled:1
```

成功或失败后都会保留以下文件：

```text
models/om/Violin.om                 # ATC 转换成功后生成的 OM
models/om/Violin.atc.log            # 完整 ATC 标准输出和错误输出
models/om/Violin.atc.summary.txt    # 返回码、OM 状态和算子兼容性摘要
```

直接查看日志和兼容性摘要：

```bash
cat models/om/Violin.atc.log
cat models/om/Violin.atc.summary.txt
```

较早一次在 CANN 8.0.0、Ascend310B1 上的默认 FP16 实测结果为：

```text
ATC_EXIT_CODE=0
OM_UPDATED=yes
OPERATOR_COMPATIBILITY=no incompatibility pattern found
ERROR_LINES=none
```

生成的 `Violin.om` 大小约为 3.9 MB，MD5 为
`7e840a90e22beb8d9ac31571e3571e2d`。ATC 日志包含
`ATC run success`，没有发现不支持算子、ONNX 解析失败或 kernel 选择失败。

该结果是历史成功基线，不表示当前 20T 环境可以稳定重复转换。2026-07-21 重启后
使用相同脚本复测时，默认 FP16 和 `mixed_float16` 都在 TBE/CannKB 初始化阶段
失败，没有生成新 OM；旧的原生 B1 FP16 OM 仍可由 ACL 加载推理。两轮时间线、
错误阶段和日志位置见 [测试故障排查记录](11-troubleshooting.md#20t-本机-atc-转换失败)。

## MIDI-DDSP stateful v2 组件

八个组件可独立转换，覆盖表情预测和帧级合成。

| 组件 | 关键输入输出 |
| :--- | :--- |
| `expression_context_forward` | 前向 token 上下文与状态 |
| `expression_context_backward` | 反向 token 上下文与状态 |
| `expression_decode` | 上下文、上一控制与下一自回归状态 |
| `synthesis_precondition` | 帧级音高、表情和乐器条件 |
| `synthesis_context_forward` | 前向帧上下文与状态 |
| `synthesis_context_backward` | 反向帧上下文与状态 |
| `synthesis_f0_decode` | 基频控制与解码状态 |
| `synthesis_timbre` | `amplitude[1]`、`harmonics[60]`、`noise_amps[65]` |


## 模型链路对照

Piano-DDSP 的 NPU 输出维度以 GRU 与学习型冲激响应结构为例。

| 特性 | Piano-DDSP | MIDI-DDSP | DDSP-VST Effect |
| :--- | :--- | :--- | :--- |
| 输入 | MIDI 帧、踏板、钢琴索引 | 完整 MIDI 文件与乐器分配 | 实体麦克风音频 |
| 主要用途 | 实时复音钢琴 | 离线高质量 MIDI 渲染 | 实时单音音色转换 |
| 复音能力 | 固定 16 声部 | 分离后逐单音声部渲染并混音 | 单音输入 |
| 控制率 | 250 Hz | 250 Hz | 50 Hz |
| 时序状态 | 显式全局与逐声部状态 | 八组件双向和自回归状态 | 512 维 Control GRU 状态 |
| 前后文 | 只依赖过去和当前帧 | 使用完整乐曲的双向上下文 | 滑动音频窗口与过去状态 |
| NPU 输出 | 96 谐波、64 噪声等控制 | 60 谐波、65 噪声等控制 | Feature 特征和 60/65 控制 |
| DSP 边界 | CPU 合成、重采样和 IR/FDN | CPU 合成、混响、stem 混音和 WAV | CPU 合成、重采样、增益和 FreeVerb |


## 转换其他模型

脚本支持替换模型、输出路径、输入形状和 SOC 版本：

```bash
bash tools/convert_onnx_to_om.sh \
  --model models/ddsp_vst/Flute.onnx \
  --output models/om/Flute \
  --input-shape 'state:512;f0_scaled:1;pw_scaled:1' \
  --soc-version Ascend310B1
```

当前 DDSP-VST 音色模型具有相同的输入契约，可以逐个执行：

```bash
for model in models/ddsp_vst/*.onnx; do
  bash tools/convert_onnx_to_om.sh --model "$model"
done
```

目前只对 `Violin.onnx` 完成了板端 ATC 实测。其他音色虽然使用相同图结构，仍应
分别检查各自生成的 `.atc.summary.txt`，不能仅根据小提琴模型的结果判定全部模型
已经转换成功。

## FP16 OM 精度验证

`tools/compare_onnx_om_precision.py` 用相同输入比较 ONNX Runtime 的 FP32 输出和
Ascend 上 `force_fp16` OM 的输出。测试分为两种模式：

- `teacher-forced`：OM 每帧使用 ONNX 的状态输入，隔离单次转换误差。
- `closed-loop`：OM 将自己的 `state_out` 回灌到下一帧，用于检查状态误差是否累积。

先在本地开发环境生成确定性的 ONNX 基准：

```bash
python tools/compare_onnx_om_precision.py reference \
  --onnx models/ddsp_vst/Violin.onnx \
  --output reports/Violin_onnx_reference_1024.npz \
  --steps 1024 --seed 20260721
```

将基准文件同步到开发板后，在板端统一 `ascend` 环境运行 OM 对比：

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh

cd ~/Documents/case3
python tools/compare_onnx_om_precision.py om \
  --om models/om/Violin.om \
  --reference reports/Violin_onnx_reference_1024.npz \
  --report reports/Violin_fp16_precision_1024.json \
  --device 0
```

1024 帧相当于约 20.48 秒的 DDSP 控制序列。本次实测的归一化均方根误差
（NRMSE）如下：

| 输出 | Teacher-forced | Closed-loop | Closed-loop 余弦相似度 |
| :--- | ---: | ---: | ---: |
| 幅度 `amplitude` | 0.199% | 0.180% | 0.999998374 |
| 有效谐波幅度 `amplitude * harmonics` | 0.223% | 0.233% | 0.999997305 |
| 噪声系数 `noise_amps` | 0.332% | 0.351% | 0.999993874 |
| GRU 状态 `state_out` | 0.093% | 0.184% | 0.999998308 |

闭环状态误差没有随 1024 帧测试发散，OM 单次推理平均约为 0.805 ms。原始
`harmonics` 分布出现过 `0.452` 的孤立最大绝对误差，但该帧的总幅度只有
`6.13e-7`，接近静音。原因是对应高次谐波在 FP32 中计算为略低于 8 kHz，FP16
舍入后变为恰好 8 kHz，从而跨过 `Less(< Nyquist)` 截止条件。乘上总幅度后的
有效谐波闭环 NRMSE 只有 0.233%，因此该孤立误差不会按原始分布数值直接反映到
合成音频幅度上。

结论是：FP16 转换确实带来可测量的舍入误差，但当前 1024 帧测试没有发现明显的
精度损失问题，也没有发现 GRU 状态持续漂移。该结果足以支持当前 DDSP 控制模型
原型继续使用 FP16 OM；最终音质验收仍应使用真实 MIDI 序列合成音频，并与 ONNX
版本进行听感和波形对比。
