---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "案例 9：智能聊天机器人"
---

<!-- _class: cover -->

# 案例 9：智能聊天机器人

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从预测下一个词元，到在开发板上完成一轮对话


<!--
请学生先说说用过的聊天程序怎样显示长回答。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**对话生成任务**" -->

## 网页逐段显示回答，模型也逐字生成吗？

问一句「请用一句中文介绍昇腾310B」，观察第一段文字和最后一个句号分别在什么时候出现。

- 先看一个词元怎样产生，解释为什么第一个字需要等待。
- 用同一道题比较两块板，再判断回答停在半句的原因。
- 在网页上完成一次对话，最后用接口检查原始回答。

准备一块8T或20T开发板、电源、网络和一台带浏览器的电脑。文字练习无需麦克风。


<!--
先收集猜测。网页接收的文字片段、分词器的词元和汉字数量可能各不相同。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**词元预测与解码**" -->

<!-- _class: section -->

# 01

## 语言模型怎样接着写

<!--
从学生熟悉的聊天记录入手，再打开模型内部。
-->

---

## 同一句话，放在不同角色下有什么区别？

用户写「只回答城市名」，模型要知道这是给它的指令。对话模板为每条消息加上角色和分隔标记。

1. 模板区分系统说明、用户提问和助手回答。
2. 分词器把整段提示切成词元（token），再查出对应编号。
3. 模型预测下一个词元，把它接到原序列后继续预测。

如果模型答完又替用户提问，先核对角色标记和对话模板。


<!--
预训练用已有序列预测下一词元。Chat和Instruct模型还做过面向对话或指令的后训练。
-->

---

<!-- _class: visual -->

## Qwen怎样从编号选出下一个词元？

<figure><img src="../experiment/img9/qwen-model-textbook.png" alt="图1　Qwen 的整体结构" style="width:100%;max-height:372px;object-fit:contain"></figure>

嵌入层把编号换成向量。经过24层解码块后，语言模型头为151936个候选词元打分。本例每步选得分最高的一项。


<!--
图中B是批大小，T是序列长度，d是向量维度。这里的层数和词表大小对应教材中的两款0.5B模型。
-->

---

<!-- _class: visual -->

## 一个解码块怎样利用前面的词？

<figure><img src="../experiment/img9/qwen-decoder-textbook.png" alt="图2　因果自注意力与残差连接" style="width:100%;max-height:372px;object-fit:contain"></figure>

因果掩码挡住未来位置，旋转位置编码保留位置信息。注意力汇集上下文，SwiGLU前馈网络变换各位置的向量。


<!--
沿两条残差路径找加号。两个子层都先做RMSNorm，再把子层输出与原输入相加。查询Q和键K决定注意力权重，值V提供汇集的信息。
-->

---

## 第一段文字出现前，模型在算什么？

**预填充**一次处理整段提示，保存每层的键和值（KV），并预测第一个新词元。**逐步解码**复用这些记录，每次追加新位置。

| 模型 | 层数 | 隐藏维度 | 查询头 | 键值头 |
| --- | ---: | ---: | ---: | ---: |
| Qwen1.5-0.5B-Chat | 24 | 1024 | 16 | 16 |
| Qwen2.5-0.5B-Instruct | 24 | 896 | 14 | 2 |

第二款每7个查询头共用一组键和值。保留的历史越长，缓存中留给新回答的位置就越少。


<!--
请学生算出14除以2。第一款采用多头注意力，第二款采用分组查询注意力。
-->

---

## 同样长的对话，键值缓存占多少空间？

课堂估算：批量为 1，24 层，每层有 2 个 KV 头，每头 64 个数。键和值都按 FP16 存放。

- 每个位置要保存 24 × 2 × 64 × 2 份数值。
- 每个值占 2 字节，每个位置共 **12 KiB**。
- 为 1024 个位置预留缓存，合计 **12 MiB**。

> 若 KV 头由 2 个增加到 16 个，其他条件不变，需要预留多少空间？

<!-- 变成 8 倍，即 96 MiB。这是张量净容量估算，不包括权重、分配对齐和其他中间结果。 -->

---

<!-- header: "案例 9：智能聊天机器人　›　**首字等待与生成耗时**" -->

<!-- _class: section -->

# 02

## 同一道题，两块板各要等多久

<!--
先看回答的长度与内容，再读耗时。
-->

---

## 允许生成80个词元，为什么只写了41个？

8T上的Qwen2.5静态KV模型收到「简单介绍一下昇腾310B」。输入占38个词元，回答共54个字符，还有重复句。

- **长度**　`completion_tokens` 为41。词元数和汉字数不同。
- **结尾**　`stop` 表示正常停止，`length` 表示用完长度预算。
- **内容**　即使正常停止，也要读一遍，找出重复句和事实错误。

把输出上限调高，能保证消除重复句吗？


<!--
上限只规定最多生成多少。请学生先预测改变上限能解决哪一种问题。
-->

---

<!-- _class: visual -->

## 20T上多生成64个词元要多久？

<figure><img src="../experiment/img9/length.png" alt="图3　20T 强制生成的请求总耗时" style="width:100%;max-height:350px;object-fit:contain"></figure>

Qwen2-1.5B改用匹配的ChatML模板后，三次都到达长度上限，每多写64个词元约多用79秒。请求256时进程提前退出。


<!--
原分词器目录缺少tokenizer_config.json，模型曾替用户提问。三次都未再出现多余角色。256档没有完整耗时，仅凭主进程消失无法认定内存不足。
-->

---

## 先让八款模型回答相同的问题

每次只启动一款MindSpore模型。8T配有16 GB内存，20T配有24 GB内存。8T的七款非默认模型另用实验配置指定板型。

1. 用「你好」预热一次，最多生成4个词元。
2. 中文问「中国的首都是哪里？只回答城市名。」
3. 英文问法国首都，同样只要城市名。每题独立测一次，最多8个词元。

8T有 **6款**、20T有 **7款**完成全部请求。哪些回答可以直接比较？


<!--
英文原题为What is the capital of France? Reply with the city only. 两板采用贪心解码，temperature=0、top_p=1。预热用JSON，两道题用SSE。TinyLlama中文回答为英文片段，另两款出现内存问题。
-->

---

<!-- _class: visual -->

## 只比较都回答「北京」的五款模型

<figure><img src="../experiment/img9/short-boards.png" alt="图4　双板中文短问答耗时" style="width:100%;max-height:390px;object-fit:contain"></figure>

两栏都从发出请求算起，单位为秒。左栏到首段文字出现，右栏到整次请求结束。每次都生成2个词元。


<!--
以Qwen2.5-1.5B为例，8T是2.20秒与4.14秒，20T是1.50秒与2.80秒。两列不能相加。图中是单次请求，包含分词、推理、解码和传输。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**生成长度与缓存**" -->

## 已经加载了权重，为什么还会内存不足？

生成时还要给中间计算和缓存分配内存。先分清进程停在哪一步。

- **Qwen1.5-1.8B** 在8T已就绪，首次生成申请约603 MiB失败，接口返回503。20T能回答两题。
- **DeepSeek-R1-Distill-Qwen-1.5B** 在8T就绪前、20T首次生成时被系统终止。两板的内核记录都指向内存不足。

```bash
free -h
dmesg -T | grep -i 'out of memory: killed process' | tail
```

核对时间和进程号。清理磁盘无法直接释放运行内存。


<!--
20T曾成功生成，保留历史结论。区分内存分配失败与内核终止进程。仅凭TBE报错不能确定原因。
-->

---

<!-- _class: visual -->

## 中文停在半句，先检查结束原因

<figure><img src="../experiment/img9/long-boards.png" alt="图5　生成 128 个词元的耗时" style="width:100%;max-height:248px;object-fit:contain"></figure>

请模型写五百字介绍太阳能发电。两板各测一次，启动后不预热。首段分别等了11.77秒和10.77秒，全文都停在「由于自由电子和空穴之间的」。

两次都生成了128个词元，结束原因为 `length`。要求五百字不会自动提高输出上限。


<!--
Qwen2.5-1.5B-Instruct，超时300秒。8T用时259.39秒，20T用时180.09秒，两份文本逐字相同。
-->

---

<!-- _class: center -->

## 回答不完整，先看文本还是停止原因？

<div class="split lesson"><div><h3>读返回字段</h3><p>检查实际生成词元数和停止原因。</p><p>若为 length，对照输出上限和上下文空间。</p></div><div><h3>读文本内容</h3><p>检查语言、重复句和替换字符。</p><p>用相同问题对照流式片段与拼接后的全文。</p></div></div>

> 回答完整却用了错误的语言，单纯提高长度上限能解决吗？


<!--
将语言遵循、文本解码和长度截断分别记录，避免根据替换字符直接判断底层原因。
-->

---

## 文字显示异常，怎样区分三类问题？

| 现象 | 保持不变 | 下一步比较 |
|---|---|---|
| 完整回答却用了另一种语言 | 模型与问题 | 检查对话模板和语言要求 |
| 逐段显示有乱码，全文正常 | 同一次返回的原始字节 | 对照逐块与连续解码 |
| 结尾停在半句 | 问题与历史 | 对照停止原因和生成上限 |

一个汉字的 UTF-8 字节可能跨越两个网络块。接收端需要保留尚未解完的字节。

<!-- 先确认完整返回是否也有异常。网络块、SSE 事件、模型词元和汉字没有固定的一一关系。 -->

---

## 1024个缓存位置够写多长？

静态KV模型每层各保存一个键张量和一个值张量，24层共48个。输入占了55个位置，最多还剩 **969个位置**。

| 强制生成256个词元 | 8T | 20T |
| --- | ---: | ---: |
| 对应板型的静态KV模型耗时 | 1969.424秒 | 1829.767秒 |

这组实验屏蔽了结束标记。日常问答应保留正常停止条件。即使缓存装得下，课堂也未必等得起。


<!--
静态模型逐个处理输入，51个输入、49个输出。另一次8T延长超时实验显存约5.9 GB。20T的另一次MindSpore实验以171个输入加853个输出占满窗口，不要混为同一组数据。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**对话服务架构**" -->

<!-- _class: section -->

# 03

## 一条消息经过哪些程序

<!--
让学生先在图中找到浏览器所在的电脑，再看开发板一侧。
-->

---

<!-- _class: visual -->

## 网页把问题交给谁？

<figure><img src="../experiment/img9/system_architecture.png" alt="图6　网页、网关和推理后端" style="width:100%;max-height:372px;object-fit:contain"></figure>

电脑通过 SSH 转发访问 7865。网页服务带着密钥访问本机网关7861。管理进程7863负责切换模型，每次只运行一个推理后端。


<!--
MindSpore使用8090，PyACL使用8084。网页默认也只在开发板本机监听，通过 SSH 转发访问。
-->

---

## 两块板从同一个默认模型开始

**首次对话**　8T和20T都用MindSpore加载Qwen1.5-0.5B-Chat，直接读取权重、模型配置和分词器，无需先转换OM。

**选做实验**　使用PyACL时，8T选择Ascend310B4的OM，20T选择Ascend310B1的OM。两块板的OM不能互换。

**切换前**　等上一轮回答结束。切换成功后清空历史，避免把原模型的对话模板带给新模型。


<!--
旧版8T独立程序固定使用PyACL。当前网页可选项由配置和文件决定。后端失败时检查日志，不自动切换到CPU或云端。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**安装与配置**" -->

<!-- _class: section -->

# 04

## 从板端准备到第一次对话

<!--
已有课堂服务的同学直接进入网页操作。独立部署的同学在同一个SSH终端依次操作。
-->

---

## 先在开发板确认芯片、端口和环境

```bash
npu-smi info
ss -ltn | grep -E ':(7865|7861|7863|8090|8084) '
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -c 'import sys, acl, mindspore, mindnlp; print(sys.executable)'
```

端口筛选没有输出时再部署。若7865已在监听，先确认是否已有课堂服务。

Python应来自 `ascend` 环境。用教材的版本检查核对Python 3.9.25、MindSpore 2.4.10和MindNLP 0.4.1。


<!--
请学生确认SSH登录的是开发板。PYTHONNOUSERSITE避免引入个人目录中的包，CANN脚本要在当前终端加载。
-->

---

## 在开发板安装聊天程序

```bash
cd ~/Ascend310B/samples/case9 || exit 1
git rev-parse HEAD
TIER=8t
python -m pip install --no-deps .
```

20T 改用 `TIER=20t`。与课程指定的提交号核对后，在同一终端配置服务。


<!--
首次使用先克隆完整仓库。安装时用 --no-deps 保留板端依赖。
-->

---

## 怎样选对配置模板和模型目录？

```bash
case "$TIER" in
  8t)  TEMPLATE=configs/release-8t.env.example ;;
  20t) TEMPLATE=configs/release.env.example ;;
esac
MODELS="$PWD"
printf '%s\n' "$TEMPLATE" "$MODELS"
```

确认打印的模板与板型相符，数据根目录应以 `samples/case9` 结尾。

首次部署按后两页准备脚本。已有 `.env` 时跳过创建步骤，直接核对配置。


<!--
在同一终端运行，保留TIER 和 MODELS。20T模板里也有语音设置，生成密钥不会打开麦克风。
-->

---

## 首次部署：读取模板并生成密钥

将本页和下一页的 Python 代码依次存入同一个新文件 prepare_chat_env.py。本页只修改内存中的文本。

```python
from pathlib import Path
import secrets, sys
template, models = map(Path, sys.argv[1:])
text = template.read_text(encoding="utf-8")
key = secrets.token_hex(32)
text = text.replace("replace-with-a-random-long-token", key)
other = "replace-with-the-same-random-long-token"
text = text.replace(other, key)
```

<!-- 两处使用同一个密钥。不要展示实际密钥或把生成的配置文件提交给其他人。 -->

---

## 让配置找到本机模型，并保留已有文件

```python
text = text.replace("/opt/ascend-edge-chat/configs",
                    str(Path.cwd() / "configs"))
names = {"ASCEND_EDGE_CHAT_DATA_DIR",
         "ASCEND_EDGE_CHAT_ACL_CANDIDATE_DATA_DIR"}
with Path(".env").open("x", encoding="utf-8") as out:
    Path(".env").chmod(0o600)
    for line in text.splitlines():
        name = line.partition("=")[0]
        if name in names:
            line = f"{name}={models}"
        print(line, file=out)
```

<!-- 续接上一页。x 只允许创建新文件，当前工作目录必须是案例目录。 -->

---

## 配置文件里写了什么？

在保留 TEMPLATE 和 MODELS 的同一终端执行。已有配置时跳过第一条命令。

```bash
python prepare_chat_env.py "$TEMPLATE" "$MODELS"
stat -c '%a %n' .env
grep '^ASCEND_EDGE_CHAT_PROFILE=' .env
```

应看到 `600 .env` 和 `qwen1.5-0.5b-chat`。权限 600 表示仅文件所有者可读写。创建时使用 `"x"`，已有文件会保留。

> 为什么只查这一行配置，不把整个文件显示在投影上？


<!--
按教程完整代码生成配置，使用案例目录作为数据根目录。不要投影密钥或整个配置文件。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**权重下载与校验**" -->

<!-- _class: visual -->

## 下载了权重，为什么还不能开始聊天？

<figure><img src="../experiment/img9/artifact_verification.png" alt="图7　下载与离线导入的校验步骤" style="width:100%;max-height:372px;object-fit:contain"></figure>

默认模型共有7个文件。权重决定网络参数，配置描述模型和生成方式，分词器负责文字与编号之间的转换。


<!--
引导学生沿图检查临时文件、字节数和SHA-256。固定版本的权重文件是model.safetensors，分词器还要用到词表与合并规则。
-->

---

## 下载后再从磁盘核对七个文件

```bash
set -a
source ./.env
set +a
python scripts/download_models.py &&
python scripts/download_models.py --check &&
python -m ascend_edge_chat verify --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR"
```


<!--
先核对配置文件，再逐行看清命令间的执行条件。
-->

---

## 如何读懂下载与离线核对结果？

- `set -a` 让脚本和Python子进程能读取配置。只加载自己核对过的文件。
- 下载后用 `--check` 核对本地文件。
- 核对 `profile` 和 `artifacts`，检查文件大小与SHA-256。校验失败时先查版本、可用空间和网络。


<!--
测试中部分小文件采用分块传输，没有Content-Length。修复后的程序仍核对最终字节数和摘要。有离线包时按教材导入。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**启动服务与多轮对话**" -->

## 一条启动命令带起聊天服务

```bash
bash scripts/verify/release-preflight.sh
hostname -I
bash scripts/run/run-chat.sh
```

预检成功后记下开发板的局域网地址。等启动终端出现这两行，再打开浏览器。

```text
default_backend=mindspore
default_model=qwen1.5-0.5b-chat
```

保持这个终端运行。预检失败查 `preflight.log`，模型加载失败查 `supervisor.log`，网页打不开查 `ui.log`。


<!--
逐行执行，预检有错误先停。runtime_lock=passed之后还要等待模型校验完成。实验结束按Ctrl+C。
-->

---

<!-- _class: center -->

## 启动返回 409，先看哪两个数

先确认错误指向模型加载前的内存余量，再比较以下数值。

| 板端 | 并行测试时的余量 | 默认启动门槛 |
|---|---:|---:|
| 8T | 4702 MB | 6144 MB |
| 20T | 7970 MB | 8192 MB |

用 `npu-smi info` 和 `free -m` 查看占用。批量任务结束并释放文件缓存后，保持原门槛重试，两板均生成了中文回答。


<!--
先读错误正文，区分内存不足和其他请求冲突。
-->

---

## 在网页上完成两轮对话

1. 电脑通过 SSH 转发 7865 端口，打开 `http://127.0.0.1:7865/`。看不到侧栏时点「设置」。
2. 在「开发板信息」核对芯片、算力、后端和模型。在「运行设置」查看「最大输出token」，默认模型初始值为32。
3. 在「给模型发送消息…」输入「只回复四个字：测试通过」，点「发送」或按Enter。
4. 点「清空」，改问「请用一句中文介绍昇腾310B」。如果结尾不完整，清空后只增加输出上限，再问一次。


<!--
在电脑执行 ssh -N -L 7865:127.0.0.1:7865 board-user@192.0.2.10，将示例账号和地址换成实际值并保持连接。Shift+Enter换行。默认模型最多可选256个词元，其他模型可能不同。
-->

---

<!-- _class: visual -->

## 20T网页示例：从哪里确认当前模型？

<figure><img src="../experiment/img9/board-20t-ui.png" alt="图8　20T 网页示例" style="width:100%;max-height:394px;object-fit:contain"></figure>

图中选的是Qwen2-0.5B-Instruct。切换后先核对「开发板信息」中的模型名，再发下一条消息。


<!--
这是以往使用其他模型的示例。首次启动默认显示Qwen1.5-0.5B-Chat。
-->

---

<!-- _class: visual -->

## 8T独立版为什么不能切换模型？

<figure><img src="../experiment/img9/board-8t-ui.png" alt="图9　8T 静态 KV 独立版" style="width:100%;max-height:394px;object-fit:contain"></figure>

图中是固定使用PyACL的独立版。按本讲步骤启动的8T默认使用MindSpore，网页只列出已配置的模型。


<!--
独立版只有64和80两个输出选项。当前程序若没有PyACL选项，继续默认对话，再核对对应芯片的OM和配置。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**普通请求与流式请求**" -->

<!-- _class: section -->

# 05

## 怎样检查一次对话是否成功

<!--
区分网页打开、网关响应、生成结束和回答正确。
-->

---

## 另开一个板端终端，检查网关

```bash
cd ~/Ascend310B/samples/case9 &&
set -a && source ./.env && set +a
curl http://127.0.0.1:7861/v1/models \
  -H "Authorization: Bearer $ASCEND_EDGE_CHAT_GATEWAY_API_KEY"
```

沿用安装时的板型和版本。这里的 `127.0.0.1` 指开发板本机。

网关公开的名称应为 `ascend-edge-chat`。返回401时检查密钥是否已载入，别把密钥贴到聊天窗口。


<!--
第二个SSH终端不会继承原终端变量。错误密钥和未知模型应被拒绝。查询模型列表成功后，还要验证实际生成。
-->

---

## 先发送一次普通请求

```bash
curl http://127.0.0.1:7861/v1/chat/completions \
-H "Authorization: Bearer $ASCEND_EDGE_CHAT_GATEWAY_API_KEY" \
-H 'Content-Type: application/json' \
-d '{
    "model":"ascend-edge-chat",
    "messages":[{"role":"user",
                 "content":"请用一句中文介绍你自己。"}],
    "temperature":0,
    "top_p":1,
    "max_tokens":32
  }'
```


<!--
先指出请求地址、认证头和问题文本。演示时保留环境变量名，不展示真实密钥。
-->

---

## 同一个问题怎样改成流式请求？

1. 先读普通请求返回的 `choices[0].message.content`。
2. 把 `curl` 换成 `curl -N`，关闭本地输出缓冲。
3. 在 `"max_tokens":32` 前插入 `"stream":true,`。

> 保持模型和问题不变，观察第一次看到文字的时机。


<!--
请学生指出客户端缓冲选项和服务端流式参数分别控制什么。
-->

---

## 一段一段返回时，怎样确认收到全文？

| 观察项 | 一次返回JSON | 逐段返回SSE |
| --- | --- | --- |
| 回答 | 读取 `message.content` | 按顺序拼接 `delta.content` |
| 停止原因 | 读取 `finish_reason` | 在末尾事件中找同一字段 |
| 是否收齐 | 检查完整响应 | 确认收到 `[DONE]` |

两板的默认模型都经网关答出「北京」。一次请求总耗时分别为8T **1.45秒**、20T **1.41秒**。

若收到429，等上一轮结束再发送。没有结束事件时，先查进程和超时记录。


<!--
在开发板本机检查首页、配置、聊天、鉴权拒绝和网关流式回答。网关请求与图4直接测工作进程的请求分开记录，不把这组结果当作浏览器点击或语音测试。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**对话评测与排障**" -->

<!-- _class: center -->

## 比较等待时间，要固定哪些条件？

<div class="split lesson"><div><h3>用户感受到的等待</h3><p>发出请求到首段文字出现，得到首段延迟。</p><p>到结束标记到达，得到请求总时长。</p></div><div><h3>让两次测量可比</h3><p>固定模型、提示词、历史和生成长度。</p><p>区分首次启动与预热后的请求，按同一方法统计。</p></div></div>

> 一次请求的时间，能直接代表另外 30 次请求的中位数吗？


<!--
让学生先判断测量起止点是否一致，再核对请求数、生成词元数与统计量。
-->

---

## 把首段等待和后续生成分开计算

Qwen2.5-1.5B 回答同一道短题。下列时间均从发出请求开始计算，单位为秒。

| 单次请求 | 看到首段 | 收到结束标记 | 首段后的时间 |
|---|---:|---:|---:|
| 8T | 2.20 | 4.14 | 1.94 |
| 20T | 1.50 | 2.80 | 1.30 |

首段后的时间包含继续生成、解码与传输。若回答只有两个词元，仅凭这两个时刻能否估算长文本的稳定生成速度？

<!-- 不能。另选固定长度的长回答，保留生成词元数和时间戳，多轮统计稳定阶段的速度。 -->

---

## 课堂练习：把接口故障和回答错误分开

从[对话练习包](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main/case9)选10道题。每题清空历史，保持生成上限和提问顺序一致。

- 先记录是否收到回答、停止原因和实际生成长度。把截断的回答单列。
- 两位同学分别给相关性、事实性、流畅性和完整性打0、1、2分。
- 选出分歧最大的一题，引用回答中的原句解释评分。

如果模型只回复了「测试通过」，能据此评价它的中文水平吗？


<!--
从prompts.jsonl的message字段取题。保存完整回答用于讨论。一次正确短答只说明该题符合要求。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**语音与模型扩展**" -->

<!-- _class: section -->

# 06

## 扩展实验：语音问答与新模型

<!--
下面设计一次语音交互，先画出识别、生成与播放的顺序。
-->

---

<!-- _class: visual -->

## 麦克风接在电脑，还是接在开发板？

<figure><img src="../experiment/img9/voice.png" alt="图10　两种录放音方式" style="width:100%;max-height:372px;object-fit:contain"></figure>

浏览器模式由电脑录放音，需要安全上下文和录音权限。板端模式由开发板访问声卡，网页只显示状态和文字。


<!--
默认关闭语音。普通局域网IP的HTTP网页不能直接完成浏览器录音练习。音频统一整理为16 kHz单声道16位WAV。
-->

---

<!-- _class: visual -->

## 怎样防止机器人听到自己的回答？

<figure><img src="../experiment/img9/turn.png" alt="图11　半双工语音问答" style="width:100%;max-height:372px;object-fit:contain"></figure>

播放前暂停收音，等回声消退再恢复。用同一句话分别连贯地读、停顿后再读，观察静音等待时间怎样影响断句。


<!--
先核对语音识别的文字，再听合成语音是否被重新识别。板端可用arecord -l和aplay -l分别查看设备，列出设备不代表录放音成功。
-->

---

## 用ChatGPT或DSH排查新模型加载失败

先核对模型来源、许可、版本、大小和摘要，再检查分词器、对话模板和目标芯片。新后端需要实现加载、状态查询、生成和释放。

- **ChatGPT**　提供脱敏的第一条错误和环境信息。没有板端访问权限时，由操作者执行诊断命令。
- **DSH**　只在授权的开发板和目录内检查环境、文件和运行日志，先只读排查。
- **共同复核**　用相同问题检查模型名、JSON、SSE、结束原因和实际文本。


<!--
BackendProvider提供start、healthy、status、stream、close。不要分享整个 .env。网页只能选择已注册的模型。
-->

---

<!-- header: "案例 9：智能聊天机器人　›　**案例小结**" -->

## 本章小结

1. **解释生成**　用预填充、逐步解码和KV缓存解释首段文字的等待时间。
2. **比较性能**　固定提示词、模型和实际输出长度，分别记录首段文字与整次请求耗时。
3. **完成对话**　两板都可从默认MindSpore模型开始，先核对网页，再检查JSON和SSE。
4. **定位异常**　没有回答查进程与内存，停在半句查停止原因，出现异常字符查分词与解码。


<!--
回到开场提问，让学生说明词元、汉字与网络分段之间的区别，再举一个生成正常但回答不合要求的例子。
-->
