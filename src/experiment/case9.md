---
title: 案例 9：智能聊天机器人
---

# 案例 9：智能聊天机器人

## 为什么回答会一个字一个字地出现

在网页上输入「请用一句中文介绍昇腾310B」，第一段文字出现后，后面的内容还在陆续补全。开发板是在逐字生成，还是已经想好了整段回答，只是网页显示得慢？

本例用 **Ascend Edge Chat** 在开发板上运行一个小型语言模型。模型每次预测一个词元（token），网页可以边接收边显示。一个词元可能包含多个字，一次网络传输也可能带来几个词元。要弄清等待时间花在哪里，可以分别记录第一段文字出现的时间和整段回答完成的时间。

准备一块 **16 GB 版 8T 或 24 GB 版 20T 开发板**、电源、网络连接和一台带浏览器的电脑。电脑和开发板应在同一可信局域网内。文字对话不需要麦克风或音箱。默认使用 Qwen1.5-0.5B-Chat 模型，由 MindSpore 和 MindNLP 在 NPU 上推理，无需先转换成 OM。若手中的 8T 开发板只有 8 GB 内存，可先阅读下文的内存容量表，并使用可选的 PyACL 静态 KV 实验。

## 大语言模型如何生成回答 {#case9-llm-basics}

### 从对话到下一个token

输入「请用一句中文介绍昇腾310B」后，程序先用对话模板把系统消息、用户消息和助手回复的起始标记拼成一段提示，再由分词器将它转换为token ID序列。一个token可能对应一个汉字、一段字词或标点，切分由词表决定。输入的每个ID经嵌入层查表后，变成一个供网络处理的向量。

语言模型用已有序列预测下一个token。预训练阶段，模型反复预测文本中给定前缀后面的真实token，并根据预测误差更新权重。Chat和Instruct版本还经过面向对话或指令的后训练。本案例加载已训练的权重做推理，板端收到的消息作为本轮输入。

推理时，语言模型头输出词表中各token的分数（logits）。本案例的常规生成采用贪心解码，在可选token中取分数最高的一个，将它接回序列，再预测下一个。这种逐步续写称为**自回归生成**。模型生成结束标记（EOS）或达到请求预算时结束，程序把已生成的ID解码成文字，并可通过服务器发送事件（SSE）分段发给网页。

### Qwen的解码器结构

本例的Qwen1.5-0.5B-Chat和Qwen2.5-0.5B-Instruct都采用仅解码器的Transformer。图1中的`B`是批大小，`T`是本次网络输入的token数，`d`是每个token在网络中的隐藏向量维数。嵌入后的向量依次通过24层解码块，再经RMSNorm和词表投影。生成时取最后一个输入位置对应的分数向量，两种模型的词表投影输出均为151936维。[Qwen1.5模型配置](https://huggingface.co/Qwen/Qwen1.5-0.5B-Chat/resolve/4d14e384a4b037942bb3f3016665157c8bcb70ea/config.json) · [Qwen2.5模型配置](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/config.json)

![Qwen从token ID、嵌入和24层解码块得到下一token分数](img9/qwen-model-textbook.png){#fig:case9-qwen-model .center width=116.1mm}

*图1　Qwen的整体网络结构。词表投影给出候选token的分数。*

解码块的两个子层分别是因果自注意力和前馈网络。因果自注意力让每个位置读取自身及之前的token。「因果」由注意力掩码实现，预测时不能提前看到后面的token。查询（Q）和键（K）决定各位置的注意力权重，值（V）提供要汇总的信息。旋转位置编码（RoPE）作用于Q和K，使注意力分数能反映token之间的相对位置。前馈网络用SwiGLU门控变换各位置的向量。两个子层都先做RMSNorm，再把子层输出与它收到的输入相加。图2的两条旁路画出了这两次残差相加。[Qwen解码块实现](https://github.com/huggingface/transformers/blob/v4.37.2/src/transformers/models/qwen2/modeling_qwen2.py)

![Qwen解码块的因果自注意力、SwiGLU前馈网络和两条残差连接](img9/qwen-decoder-textbook.png){#fig:case9-qwen-decoder .center width=114.4mm}

*图2　单个Qwen解码块。加号表示将子层的输出与该子层的输入逐元素相加。*

**表1　Qwen1.5与Qwen2.5的解码层和注意力头**

| 模型 | 解码层数 | 隐藏维度 | Q头 / KV头 | 注意力方式 |
| --- | ---: | ---: | ---: | --- |
| Qwen1.5-0.5B-Chat | 24 | 1024 | 16 / 16 | 多头注意力（MHA） |
| Qwen2.5-0.5B-Instruct | 24 | 896 | 14 / 2 | 分组查询注意力（GQA） |

Qwen1.5的每个查询头有独立的一组键和值。Qwen2.5每7个查询头共享一组键和值，每层只需缓存2组KV头的数据。

### 预填充、逐步解码与KV缓存

处理提示词的阶段称为**预填充**。在常见实现中，模型一次处理提示序列，建立各层的K、V缓存，并得到第一个新token所需的分数。进入解码后，每步只为新输入的token计算各层的K和V，追加到缓存并读取前面保存的数据。KV缓存因此减少了对历史token的重复计算，所需的内存会随缓存容量增加。

选用 PyACL 时，程序使用单token计算图，提示词也逐token写入缓存。本例的 Qwen2.5 OM为24层分别准备K和V缓存，共48个缓存张量，每个张量的形状为`1×2×1024×64`，依次对应批大小、KV头数、缓存位置数和每头维度。这里的1024是该OM的固定窗口。一次请求能生成多长，还要看输入已占用的位置和服务的请求预算。[静态 KV 模型与张量说明](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/10-8t-static-kv-release.md)

输入和输出共用这段空间。保留的对话轮次越多，输入占去的位置就越多，留给新回答的位置也就越少。

## 模型能写多长，回答要等多久

### 允许生成 80 个词元，为什么只写了 41 个

在 8T 上用 Qwen2.5 静态 KV 模型问「简单介绍一下昇腾310B」，输入占了 38 个 token。虽然允许生成 80 个 token，模型写到第 41 个就结束了。返回的 54 个字符里还有重复句。由此可以分别检查三件事。

- **长度**看 `completion_tokens`。这里实际生成了 41 个 token，和汉字数不同。
- **是否截断**看 `finish_reason`。`stop` 表示模型正常停止，`length` 表示已达到长度限制。遇到后者，先检查句子是否完整。
- **内容**要读原文。即便正常停止，也可能出现重复、答非所问或事实错误。

### 对话模板会怎样影响回答 {#_20t-长输出边界实测示例}

在 20T 上测试 Qwen2-1.5B-Instruct 时，模型答完第一轮又开始替用户提问。检查发现，分词器目录缺少 `tokenizer_config.json`，程序用了另一种模型的角色标记。改用适合 Qwen2 的 ChatML 模板后，前三档回答都没有再出现多余的角色标记或替换字符 `U+FFFD`。

![20T 开发板上生成不同数量词元的请求耗时](img9/length.png){#fig:case9-length .center width=143mm}

*图3　20T 上 Qwen2-1.5B-Instruct 强制生成不同长度文本的耗时*

图3记录的是网页流式请求的总耗时。由 64 增至 128 个 token，多花了约 79 秒。再增加 64 个 token，又多花了约 79 秒。这三次都以 `length` 结束。请求 256 个 token 时，推理进程在输出结束前退出，日志中有 `main process disappeared`，没有完整耗时可画。该模型在这套环境中只开放到 192 个 token。仅凭这条日志还不能断定内存不足。

### 两块板上怎样选择模型

先用表2的第一行完成短对话，再根据需要试其他模型。JSON 请求一次返回完整回答，SSE 请求分段返回。表中「请求」指允许生成的最大长度，「生成」指实际输出量。8T 一列来自 16 GB 设备，使用 CANN 8.0.0、Python 3.9.25、MindSpore 2.4.10 和 MindNLP 0.4.1。各行的输入和长度不同，不能据此给两块板的速度排名。

**表2　MindSpore 在 20T 和 16 GB 版 8T 上的历次生成记录**

| 模型 | 20T Ascend310B1实测 | 16GB 8T Ascend310B4实测 |
| --- | --- | --- |
| Qwen1.5-0.5B-Chat | 统一环境下通过JSON、SSE和10次短请求测试 | JSON、SSE通过；长输出实测生成256 token，耗时149.807秒 |
| Qwen1.5-1.8B-Chat | JSON、SSE和短请求稳定性通过 | 权重加载成功；首次请求8 token时出现内存分配错误`Alloc failed` |
| Qwen2-0.5B-Instruct | JSON、SSE通过，短请求10/10；请求64 token时生成46 token后自然停止 | 请求8和64 token的JSON响应通过，两档均未出现替换字符`U+FFFD` |
| Qwen2-1.5B-Instruct | 修正ChatML模板后实测生成64、128和192 token；请求256 token时推理进程在SSE结束前退出 | 请求8和32 token的JSON响应通过，两档均未出现`U+FFFD` |
| Qwen2.5-0.5B-Instruct | 延长客户端超时后，JSON、SSE和短请求稳定性通过 | JSON生成通过，测试覆盖256 token请求 |
| Qwen2.5-1.5B-Instruct | NPU占用较低时API生成通过；高占用时出现`Alloc failed`，历史回答出现`U+FFFD` | 中文生成32、64和96 token时文本完整；生成128 token时两次出现`U+FFFD`，同档英文正常 |
| TinyLlama-1.1B-Chat | 短请求通过；历史长输出出现`U+FFFD`和TBE相关故障 | 英文请求8、32和64 token的JSON响应通过，未见替换字符或角色标记 |
| DeepSeek-R1-Distill-Qwen-1.5B | 能通过接口在 NPU 上生成回答；历史短预算样本出现`<think>`前缀和事实错误 | 加载阶段出现TBE子进程错误，推理进程未就绪，未获得API响应 |

读表时要区分“加载成功”和“能回答问题”。例如，8T 能加载 Qwen1.5-1.8B 的权重，但第一次生成时申请内存失败。Qwen2.5-1.5B 则能生成较长文本，中文出现替换字符时可先对照同长度的英文输出，再检查分词和解码。表中各模型还没有统一的人工中文评分。

[20T板端记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/04-validation-and-limitations.md) · [8T长输出记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/16-8t-16gb-mindspore-validation.md) · [8T模型实测矩阵](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/17-8t-16gb-model-validation-matrix.md)

### 按模型选择板卡内存 {#case9-model-memory}

Ascend310B4 的 8T 开发板有 8 GB 和 16 GB 两种内存容量。两者算力相同，能装入的模型和运行时缓存却可能不同。模型权重文件只占运行内存的一部分，框架初始化、中间结果和 KV 缓存也需要空间。

#### 三种容量与逐模型运行结果

下表综合 2026-12-20 三板统一环境复测及此前逐模型实验，软件组合为 CANN 8.0.0、NPU 驱动 25.2.0、Python 3.9.25、MindSpore 2.4.10 和 MindNLP 0.4.1。本轮重新执行了 8 GB 的静态 KV、16 GB 和 24 GB 的默认 MindSpore 模型，其他候选沿用已归档的历史实测。权重包体积包含同一配置的分词器及配置文件，PyACL 一行记录 B4 OM 文件体积。

| 模型和推理方式 | 权重包约 GiB | 8 GB / 8T | 16 GB / 8T | 24 GB / 20T | 最低已验证成功容量 |
| --- | ---: | --- | --- | --- | --- |
| Qwen1.5-0.5B-Chat / MindSpore | 1.17 | 实测失败，启动预检 | 实测通过，历史生成 256 token | 实测通过，JSON/SSE | 16 GB，需足够空闲内存 |
| Qwen1.5-1.8B-Chat / MindSpore | 3.43 | 未测试，启动前置条件受阻 | 实测失败，首次生成分配不足 | 实测通过，短生成 | 24 GB |
| Qwen2-0.5B-Instruct / MindSpore | 0.93 | 未测试，启动前置条件受阻 | 实测通过，8/64 token 请求 | 实测通过，短请求和 46 token 生成 | 16 GB |
| Qwen2-1.5B-Instruct / MindSpore | 2.88 | 未测试，启动前置条件受阻 | 实测通过，8/32 token 请求 | 实测通过，64/128/192 token；256 token 曾中断 | 16 GB，短生成 |
| Qwen2.5-0.5B-Instruct / MindSpore | 0.93 | 未测试，启动前置条件受阻 | 实测通过，256 token 请求 | 实测通过，JSON/SSE | 16 GB |
| Qwen2.5-1.5B-Instruct / MindSpore | 2.89 | 未测试，启动前置条件受阻 | 实测有条件通过，中文至 96 token 文本完整；128 token 曾异常 | 实测有条件通过，高占用时曾分配失败 | 16 GB，受测预算内 |
| TinyLlama-1.1B-Chat / MindSpore | 2.05 | 未测试，启动前置条件受阻 | 实测通过，英文 8/32/64 token 请求 | 实测通过，短请求；长输出曾异常 | 16 GB，英文短生成 |
| DeepSeek-R1-Distill-Qwen-1.5B / MindSpore | 3.32 | 未测试，启动前置条件受阻 | 实测失败，加载退出 | 实测有条件通过，曾生成，另有 OOM | 24 GB，稳定下限未知 |
| Qwen2.5-0.5B-Instruct / PyACL 静态 KV | 1.18 | 实测通过，worker 与完整网页服务短答 | 实测通过，独立长生成 | 实测通过，B1 专用 OM | 8 GB，B4 专用短生成 |

「实测失败」（`observed-fail`）表示已执行相应操作并观察到失败。「未测试」（`untested`）表示尚未独立执行该模型的加载和生成。8 GB 板只有默认 MindSpore 模型实际执行了启动预检并因内存不足退出，其余七款尚未逐个加载，当前均受同一启动前置条件阻塞（`blocked`）。「实测有条件通过」表示有成功生成的记录，也保留其他负载、长度或语言条件下的失败及异常。

#### 模型实际内存占用与启动余量

| 内存指标 | 8 GB / 8T | 16 GB / 8T | 24 GB / 20T |
| --- | ---: | ---: | ---: |
| NPU 记账总量 | 7,546 MB | 15,610 MB | 23,673 MB |
| MindSpore 启动最低记账空闲要求 | 6,144 MB | 6,144 MB | 8,192 MB |

下表记录已完成的独立内存采样实验。「最高采样占用」是 `npu-smi` 在相应运行中记录的整板使用量，包含系统及其他记账内存。各模型缺少的独立峰值仍为未测量。

| 板卡及推理实验 | 实际内存观测 | 运行现象 |
| --- | --- | --- |
| 8 GB，Qwen1.5-0.5B MindSpore | 启动预检已用 6,116 MB，空闲 1,430 MB | 实测失败，权重未加载 |
| 8 GB，Qwen2.5-0.5B 静态 KV worker | 最高采样占用 6,253 MB | HTTP 200，生成 2 token「北京」 |
| 8 GB，Qwen2.5-0.5B 静态 KV 完整服务 | 最高采样占用 6,207 MB | 网页、网关和真实短生成通过 |
| 16 GB，Qwen1.5-0.5B MindSpore | 启动预检空闲 6,545 MB；最高采样占用 14,960 MB | 短生成通过，剩余约 650 MB |
| 16 GB，Qwen1.5-0.5B MindSpore 历史长生成 | 生成 256 token 时占用达 14,603 MB | 生成通过 |
| 24 GB，MindSpore 历史长文本实验 | 生成 850 token 时 NPU 峰值 14,444 MB，进程 RSS 约 4.01 GiB | 生成通过，临时长输出实验配置 |

本轮统一环境复测中，16 GB 板的前两次 MindSpore 启动预检分别仅余 2,498 MB 和 5,680 MB，均低于 6,144 MB 的保护值。待其他案例完成并定向释放相关普通文件缓存后，第三次启动成功。三个档位均实际返回 HTTP 200、生成 2 个 token；8 GB 静态 KV、16 GB MindSpore 和 24 GB MindSpore 分别用时 67.91、60.42、60.70 秒就绪。24 GB 此前一次完整服务验证超过 90 秒等待时限，延长等待后成功，首次超时未证实为内存不足。

随后新增一块 8 GB B4，使用相同模型和固定公开版本复测。默认 MindSpore 实测预检空闲 2,585 MB，仍因低于 6,144 MB 启动保护值而退出；静态 KV 完整服务用时 67.73 秒就绪，最高 NPU 记账采样 6,969 / 7,546 MB，生成结束采样 5,923 MB，实际回答「北京」。24 GB B1 同期复测默认 MindSpore，60.60 秒就绪，最高 NPU 记账采样 18,839 / 23,673 MB，也实际生成 2 个词元。两块板的结果验证了上述容量档位，新增 8 GB 板的其他 MindSpore 模型仍保持未测试状态。

2026-12-20 同步公开提交 `6a48209655018a76b89de24d0cfb4577a1878465` 后，8 GB B4（测试板 A）在模型文件校验期间发生存储 I/O 错误，文件系统变为只读，CLI、软件测试和 NPU 查询均以信号 7（SIGBUS）终止，随后 SSH 连接重置。该轮完整聊天服务未测试，无法由此次故障判断模型内存需求，存储根因仍待查。

同规格的 8 GB B4（测试板 B）完成独立复测，数据与 21 个模型文件校验通过，206 项软件测试通过。默认 Qwen1.5-0.5B Chat / MindSpore 在启动前再次触发 HBM 保护（`observed-fail`），空闲记账量 2,419 MB，启动要求 6,144 MB。Qwen2.5-0.5B Instruct / PyACL 静态 KV 完整服务实际生成通过（`observed-pass`），67.64 秒就绪，网页、网关及问答 HTTP 200；输入 39 个词元、生成 2 个词元「北京」，最高 NPU 记账采样为 6,966 / 7,546 MB。本轮复测维持表中的最低已验证物理容量结论。

不同模型的独立内存峰值还需按相同输入、精度、输出预算和采样协议逐一测量。上表的 6,144 MB、8,192 MB 是启动保护值，最低已验证物理容量来自成功生成的离散板卡档位。读取内存时还需区分 Linux 可用内存、NPU 记账余量和实际分配器可用内存。[完整容量与失败记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/18-memory-capacity-validation.md)保留各档位证据。

### 同一个问题，两块板要等多久 {#case9-board-latency}

试着问「中国的首都是哪里？只回答城市名。」从发出请求到看到第一个字，要等多久？再等多久，才能确认回答已经结束？图4左边从发送请求计时，直到收到第一段非空文字，右边从同一时刻计时，直到收到流式结束标记 `[DONE]`。这两段时间有重叠，不能相加。

这次用 16 GB 的 8T 和 24 GB 的 20T 分别运行表2的 8 款 MindSpore 模型。每次只启动一款，先发一次「你好」预热，最多生成 4 个 token。随后依次用中文问中国首都、用英文问法国首都，每题只测一次，不带对话历史，最多生成 8 个 token。两板都设 `temperature=0`、`top_p=1`。8T 除默认模型外，其余 7 款使用单独的实验配置指定板型。

![五款 Qwen 模型回答北京时两块板的首段文字耗时和请求总耗时](img9/short-boards.png){#fig:case9-short-boards .center width=143mm}

*图4　8T 和 20T 回答同一道中文短问题的耗时（均生成 2 个 token）*

图4中的 5 款模型在两板上都只回答了「北京」和「Paris」。以 Qwen2.5-1.5B 为例，8T 等了 2.20 秒看到首段文字，4.14 秒收到结束标记。20T 分别用了 1.50 秒和 2.80 秒。这里测到的是一次请求的等待时间，包含分词、推理、解码和传输。换一个问题，耗时也会变化。

**为什么图里只有 5 款？** 8T 有 6 款完成了预热和两次问答，20T 有 7 款。两板上的 TinyLlama 都把中文题答成了「Beijing is the capital city of」，用完 8 个 token 还没说完。英文题虽然答对了城市，也多写了一整句。它能接收请求，但没有按要求只给出城市名。另两款模型在部分测试中没有生成回答，无法比较耗时。

### 模型已经加载，为什么还会内存不足

模型加载后，生成第一个词还要为中间计算和缓存分配内存。遇到网页迟迟没有回答，先看工作进程是否就绪，再检查第一次请求的返回值。

- **Qwen1.5-1.8B-Chat** 在 16 GB 8T 上已经就绪，第一次请求却返回 HTTP 503。MindSpore 报出 `Alloc failed, size:632186368`，表示这次申请约 603 MiB 内存失败。24 GB 20T 完成了两次问答，中文回答共用 2.96 秒，英文回答共用 2.10 秒。
- **DeepSeek-R1-Distill-Qwen-1.5B** 在 16 GB 8T 上还没就绪就退出了，在 24 GB 20T 上则在就绪后的第一次生成中断开连接。两板的 Linux 内核日志都记录了内存不足（OOM）时被终止的进程，进程号与推理进程一致。表2保留了 20T 以前能生成回答的记录，可见同一模型在不同运行条件下的表现会有差异。
- **Qwen2.5-1.5B-Instruct** 在 24 GB 20T 上已有低占用条件下成功生成的记录，高占用时则出现 `Alloc failed`。16 GB 8T 的部分 128 token 中文回答出现替换字符 `U+FFFD`，这是文本输出异常，内存分配失败仍需对应的分配器或内核日志证实。

在开发板终端用 `free -h` 查看系统可用内存，用 `dmesg -T | grep -i 'out of memory: killed process' | tail` 查找内核记录，核对时间和进程号。只看到 `main process disappeared` 还无法判断原因。清理磁盘能腾出文件空间，无法直接解决运行内存不足。首次练习可先用 Qwen1.5-0.5B-Chat 完成问答。

### 中文回答停在半句，怎样判断原因

重新启动 Qwen2.5-1.5B-Instruct，等模型就绪后直接问「请用中文写一篇五百字的科普文章，详细说明太阳光如何转化为电能。」这次不预热，两板各测一次，生成上限为 128 个 token，超时设为 300 秒。

![Qwen2.5-1.5B 在两块板上生成 128 个词元时的首段文字耗时和总耗时](img9/long-boards.png){#fig:case9-long-boards .center width=143mm}

*图5　Qwen2.5-1.5B-Instruct 在 8T 和 20T 上生成 128 个 token 的耗时*

图5中，8T 和 20T 分别用时 259.39 秒和 180.09 秒。两板返回的文字完全相同，都停在「由于自由电子和空穴之间的」。查看 `finish_reason`，两次都是 `length`。要求写五百字，并不会自动提高程序设置的生成上限。

表2还记录了另一种情况。8T 以前两次生成 128 个 token 时，中文里都出现了替换字符 `U+FFFD`，同长度的英文正常。这次两板的完整回答都没有出现该字符。若再次遇到，先保存完整回答，比较同一问题在不同长度下的结尾，再用相同上限测试英文，检查分词器和流式解码。单次没有复现，还不能说明问题已消失。

### 静态 KV 缓存能装下多少词元

Qwen2.5-0.5B-Instruct 的静态 KV 模型预留了 1024 个位置。若提示词已占 55 个，理论上还剩 969 个。一次 8T 实验临时延长超时，分别生成了 80、128 和 256 个 token，最后一次约用 1983.8 秒，NPU 内存占用维持在约 5.9 GB。缓存能放下 969 个词元，不代表课堂上适合等这么久。

另一次实验屏蔽了结束标记，让模型连续生成 256 个 token。16 GB 版 8T 使用本地转换的 OM，耗时 1969.424 秒；20T 使用对应的实验版 OM，耗时 1829.767 秒。两次 512 个 token 的实验都没有得到完整结果，8T 是手动中止，20T 未收到完整响应。日常对话保留结束标记，不必让模型写满上限。

20T 上还做过一次 MindSpore 长文本实验。相同的 171 个输入 token，生成 256 个用时 143.984 秒。临时提高上限后，生成 850 个用时 507.982 秒，生成 853 个用时 483.612 秒。最后一次正好用完 1024 个位置。单次耗时会波动，不能据两次记录推断多写几个字反而更快。



## 从网页提问到开发板回答 {#系统架构}

![浏览器经UI服务和网关访问默认的 MindSpore 或选配的 PyACL 后端](img9/system_architecture.png){#fig:case9_system_architecture .center width=122.5mm}

*图6　浏览器、网页服务、网关和两种推理方式*

1. 电脑经 SSH 转发访问开发板的 `7865` 端口。网页服务保存最近的对话，把本轮问题和上下文一起交给网关。
2. 网关在开发板本机的 `7861` 端口检查 Bearer 密钥。密钥由网页服务保管，浏览器无须填写。
3. 默认由 `8090` 端口的 MindSpore 进程生成回答。选用 PyACL 时，由 `8084` 端口的进程调用对应芯片的 OM。网关把生成的内容分段送回网页。

负责切换模型的程序只在开发板本机监听 `7863`。同一时间只运行一个推理后端。网页本身没有登录功能，能访问 `7865` 的人都能提交问题。请只在可信局域网使用，不要把这个端口开放到公网。

## 在开发板上开始第一次对话

已有课堂服务时，向老师确认开发板地址，直接阅读[在网页上提问](#case9-chat)。需要自己部署时，先确认开发板装好了匹配的驱动、CANN 和 `ascend` 环境，再准备程序和模型。

### 在板上检查环境和端口

在电脑上通过 SSH 登录开发板。下面的命令都在**开发板的 Bash 终端**执行。先看芯片型号，再检查聊天服务要用的端口。

```bash
npu-smi info
ss -ltn 'sport = :7865 or sport = :7861 or sport = :7863 or sport = :8090 or sport = :8084'
```

在第一条命令的输出中找到芯片型号和内存用量。Ascend310B4 对应 8T，Ascend310B1 对应 20T。第二条命令只列出正在监听的 TCP 端口。只有表头时，这几个端口都没有服务监听。如果已列出 `7865`，先确认是否已有可用的课堂服务，不要重复启动或停止别人的进程。

接下来让当前终端使用 `ascend` 环境，并加载 CANN。`PYTHONNOUSERSITE=1` 让 Python 忽略个人目录里的包，避免误用其他版本。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python - <<'PY'
import sys
import acl, mindspore, mindnlp
print(sys.executable, sys.version.split()[0])
print("PyACL", acl.__file__)
print("MindSpore", mindspore.__version__, "MindNLP", mindnlp.__version__)
PY
```

`python -` 从终端读取一小段程序，单独一行的 `PY` 标志代码结束。`sys.executable` 应指向 `ascend` 环境，Python 版本应为 3.9.25。`acl.__file__` 告诉我们实际载入了哪一份 PyACL。本例测试使用 MindSpore 2.4.10 和 MindNLP 0.4.1。若出现 `ModuleNotFoundError`，先按[开发板环境](../appendix/appendix1.md)检查缺少的组件，暂时不要下载模型。

### 取出本例程序

首次安装执行 `git clone https://github.com/zhouxzh/Ascend310B.git ~/Ascend310B`。已有仓库时直接进入案例目录，核对课程指定的提交。以下命令在已激活 `ascend` 的终端执行。

```bash
cd ~/Ascend310B/samples/case9 || exit 1
git rev-parse HEAD
python -m pip install --no-deps .
```

末尾的点代表当前目录，`--no-deps` 让 pip 使用已装好的依赖，避免更换板上的框架版本。

### 给程序指定模型目录和网关密钥

下列步骤适用于已经验证默认 MindSpore 路径的 16 GB 8T 和 24 GB 20T。程序启动时读取 `.env`。先用 `npu-smi info` 确认板型和内存总量；16 GB 8T 用 `TIER=8t`，24 GB 20T 改为 `TIER=20t`。8 GB 8T 可直接采用[独立 PyACL 静态 KV 安装与运行步骤](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/10-8t-static-kv-release.md)。

```bash
TIER=8t
case "$TIER" in
  8t)  TEMPLATE=configs/release-8t.env.example ;;
  20t) TEMPLATE=configs/release.env.example ;;
esac
MODELS="$PWD"
printf '%s\n' "$TEMPLATE" "$MODELS"
```

`case` 根据板型选择模板。确认打印的路径末尾是 `samples/case9`。首次部署执行下面的代码，已有 `.env` 时先核对配置，保留原密钥。

```bash
python - "$TEMPLATE" "$MODELS" <<'PY'
from pathlib import Path
import secrets, sys

template, models = map(Path, sys.argv[1:])
text = template.read_text(encoding="utf-8")
key = secrets.token_hex(32)
text = text.replace("replace-with-a-random-long-token", key)
text = text.replace("replace-with-the-same-random-long-token", key)
text = text.replace("/opt/ascend-edge-chat/configs", str(Path.cwd() / "configs"))

folders = {"ASCEND_EDGE_CHAT_DATA_DIR": models,
           "ASCEND_EDGE_CHAT_ACL_CANDIDATE_DATA_DIR": models}
with Path(".env").open("x", encoding="utf-8") as out:
    Path(".env").chmod(0o600)
    for line in text.splitlines():
        name = line.partition("=")[0]
        print(f"{name}={folders[name]}" if name in folders else line, file=out)
PY
```

- `sys.argv[1:]` 读取命令行传入的模板文件名和模型目录。`Path.cwd()` 是当前的 `samples/case9`，用它替换模板中示例安装位置，保留两份清单各自的文件名。
- `secrets.token_hex(32)` 生成随机密钥。20T 模板还为语音服务预留了同一密钥，替换它不会开启录音。密钥只写入板上的文件。
- `partition("=")[0]` 取等号左边的变量名。两个数据根目录都指向案例目录，程序在 `models/checkpoints/mindspore/` 查找权重。
- `"x"` 只允许新建文件，已有文件时会报 `FileExistsError` 并保留原内容。`0o600` 限制为只有当前用户可读写。

下面只查看目录和模型名称，避免在屏幕上显示密钥。

```bash
stat -c '%a %n' .env
grep -E '^ASCEND_EDGE_CHAT_(PROFILE|DATA_DIR|MODEL_CATALOG|ACL_CANDIDATE_CATALOG|ACL_CANDIDATE_DATA_DIR)=' .env
```

第一行应为 `600 .env`。默认模型应为 `qwen1.5-0.5b-chat`，模型清单应以 `release-model-catalog.json` 结尾。后端清单应与板型一致，分别为 `8t-backend-catalog.json` 或 `20t-backend-catalog.json`。如果仍看到 `/opt/ascend-edge-chat`，先修正对应的配置项再继续。

### 下载模型并核对文件 {#启动服务}

两块板使用[同一版 Qwen1.5 权重](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case9)。下载脚本按算力选择其他配套文件。

![模型文件写入临时文件后校验，通过则原子改名，失败则清理并中止](img9/artifact_verification.png){#fig:case9_artifact_verification .center width=118.8mm}

*图7　下载或离线导入时的文件校验*

先把自己刚创建并检查过的配置读入当前终端。`source` 会执行文件中的 Shell 语句，只加载自己确认过的文件。

```bash
set -a
source ./.env
set +a
```

这里为什么要写 `set -a`？直接加载配置时，变量只在当前 Shell 里可用。打开这个选项后，新定义的变量会传给下载脚本和 Python 子进程。`set +a` 关闭自动导出，已导出的变量仍然有效。

```bash
python scripts/download_models.py &&
python scripts/download_models.py --check &&
python -m ascend_edge_chat verify --data-dir "$ASCEND_EDGE_CHAT_DATA_DIR"
```

前两行按 `models/manifest.json` 下载并离线校验。最后一行核对默认模型的 `profile` 和 `artifacts`。校验失败时，先检查文件路径、剩余空间和网络连接。课堂测试题可用 `python scripts/download_datasets.py` 下载，运行 `python scripts/download_datasets.py --check` 复核。

### 启动服务并确认后端

```bash
bash scripts/verify/release-preflight.sh
```

先找 `runtime_lock=passed`，再检查 Python 和各个模块的实际位置。脚本最后还要验证模型，所以等整条命令成功结束再继续。若提示依赖版本不符，核对前面打印的 Python 路径和模块版本，避免在另一个环境里反复重装。

```bash
hostname -I
bash scripts/run/run-chat.sh
```

第一行列出开发板地址，记下与电脑处在同一局域网的地址。第二行会读取 `.env`，启动负责管理模型的进程，再启动推理、网关和网页服务。它会一直占用这个终端，等下面两行出现后再打开浏览器。

```text
default_backend=mindspore
default_model=qwen1.5-0.5b-chat
```

启动出错时查看本次运行目录里的 `preflight.log`、`supervisor.log` 和 `ui.log`，分别对应环境检查、模型管理和网页服务。默认运行目录位于 `run/reports/` 下，名称以 `chat-` 开头。全部练习结束后，在这个终端按 `Ctrl+C` 停止本次服务。

使用 ChatGPT 或 DSH 辅助排查时，说明板型、工作目录、执行到哪条命令、预期看到什么，以及实际出现的第一条错误。例如，预检通过但网页打不开，可以对照 `ss -ltn` 的结果与 `ui.log` 查找原因。只提供相关几行，隐藏密钥，不要粘贴整个 `.env`。

### 启动时返回 HTTP 409 怎么办 {#case9-memory-check}

先读响应里的错误原因。如果出现 `hbm_accounted_headroom_insufficient`，比较可用余量 `accounted_free_mb` 和启动门槛 `minimum_accounted_free_mb`。默认 MindSpore 后端在 8T 上要求 6144 MB，在 20T 上要求 8192 MB。这里检查的是加载模型之前的余量，与生成过程中耗尽内存的情况不同。

在板端另开一个终端，执行 `npu-smi info` 查看设备占用，用 `free -m` 查看系统内存。系统的可用内存与服务报告的余量计算方式不同。若其他实验还在运行，等它们结束，再按上节步骤启动。不要仅凭状态码降低门槛或终止其他人的进程。

例如，并行测试时 8T 仅余 4702 MB，20T 仅余 7970 MB，两块板都拒绝启动。批量任务结束并释放本次测试文件占用的缓存后，保持原门槛重试，两板的 Qwen1.5-0.5B-Chat 都生成了 17 个词元的中文回答。

### 在网页上提问 {#case9-chat}

网页默认只监听开发板本机。若沿用旧的 `.env`，请先将 `ASCEND_EDGE_CHAT_UI_HOST` 设为 `127.0.0.1` 再启动。另开一个电脑终端，将示例账号和 IP 换成实际值，执行以下命令并保持连接。

```bash
ssh -N -L 7865:127.0.0.1:7865 board-user@192.0.2.10
```

1. 在电脑浏览器打开 `http://127.0.0.1:7865/`。找不到侧栏时点「设置」。
2. 查看「开发板信息」中的「芯片」「算力」「后端」和「模型」。第一次使用默认配置时，应看到 MindSpore 和 Qwen1.5-0.5B-Chat。再看「运行设置」中的「模型」和「最大输出 token」。默认模型的输出长度设为 32 个 token，上限 256 个，其他模型可选的长度可能不同。
3. 在「给模型发送消息…」输入框中写下「只回复四个字：测试通过」，点「发送」或按 Enter。Shift+Enter 可以换行。观察首段文字出现后，回答是否继续更新。等本轮结束再提问。
4. 点「清空」，改问「请用一句中文介绍昇腾310B」。核对回答用的语言和事实。如果句子被截断，清空后只增加「最大输出 token」，用原问题再试一次。

![20T 版 Ascend Edge Chat 前端页面](img9/board-20t-ui.png){width=620px .center}

*图8　20T 上运行 Qwen2-0.5B-Instruct 的网页示例*

![8T 版 Ascend Edge Chat 固定 ACL 后端页面](img9/board-8t-ui.png){width=620px .center}

*图9　8T 上单独运行 Qwen2.5 静态 KV 模型的网页示例*

图8和图9记录了两次不同的实验。图9的独立版固定使用 PyACL，不能在网页切换模型。现在两块板用同一程序启动，侧栏列出的模型取决于本机配置和文件。若「运行后端」中没有 PyACL，先用默认模型完成对话，再检查芯片对应的 OM 和配置文件。

### 切换模型时为什么要清空对话

不同模型的分词器和对话模板可能不同。等回答结束后，在「运行设置」里选择已经安装好的模型。程序先检查文件，再停止旧的推理进程，加载新模型。切换成功后会清空对话，核对「开发板信息」后再发消息。生成过程中选择器会暂时禁用。切换失败时先查看提示，确认原模型是否已恢复。

选做 PyACL 实验时，8T 使用适配 Ascend310B4 的 OM，20T 使用适配 Ascend310B1 的 OM。即使名称相同也不能交换文件。8T 独立版使用 51 个输入、49 个输出，其中 48 对用于传递各层的键和值。可对照[8T 模型文件与安装步骤](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/10-8t-static-kv-release.md)和[20T 静态 KV 实验](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/14-20t-b1-static-kv-token-ceiling.md)。

## 怎样检查聊天程序的结果 {#src-experiment-case9-board-evidence}

### 对照一次返回和逐段返回 {#调用-openai-兼容接口}

保持聊天服务运行，另开一个板端终端，回到同一案例目录并读取网关密钥。

```bash
cd ~/Ascend310B/samples/case9 &&
set -a && source ./.env && set +a
```

先查询网关公开的模型名，再发送一条消息。这里的 `127.0.0.1` 指开发板本机，所以不能在电脑的普通终端直接运行这两条命令。

```bash
curl http://127.0.0.1:7861/v1/models \
  -H "Authorization: Bearer $ASCEND_EDGE_CHAT_GATEWAY_API_KEY"

curl http://127.0.0.1:7861/v1/chat/completions \
  -H "Authorization: Bearer $ASCEND_EDGE_CHAT_GATEWAY_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{
    "model":"ascend-edge-chat",
    "messages":[{"role":"user","content":"请用一句中文介绍你自己。"}],
    "temperature":0,
    "top_p":1,
    "max_tokens":32
  }'
```

`-H` 添加请求头。第一条命令在请求头中提供 Bearer 密钥，返回的模型名应为 `ascend-edge-chat`。第二条命令用 `-d` 发送 JSON 数据。`messages` 中的 `role` 表示谁在说话，`content` 是问题，`max_tokens` 限制回答长度。收到 JSON 后，读 `choices[0].message.content` 看回答，读 `choices[0].finish_reason` 看结束原因，再对照 `usage` 里的输入与输出长度。

把第二条命令的 `curl` 改为 `curl -N`，在 `"max_tokens":32` 前加一行 `"stream":true,`。`stream` 让服务逐段发送，`-N` 关闭 curl 的输出缓冲，方便观察文字到达的顺序。找出以 `data:` 开头的事件，观察第一段文字和末尾的 `[DONE]`。两种请求都使用贪心解码，保持 `temperature=0` 和 `top_p=1`。

网关接受 `system`、`user` 和 `assistant` 三种角色，请求体最大 256 KiB。上下文窗口为 1024 时，输入和预留输出合计不能超过 1024 个 token。网页服务在内存中最多保留 4 条消息和 4000 个字符，清空或重启后不再保留。

### 为什么首段文字要等很久

- **20T 的一次短对话。** 图8的 Qwen2-0.5B-Instruct 在一次流式请求中，首个 token 用了 723.051 毫秒，全部完成用了 1370.604 毫秒，平均每秒 1.459 个 token。这里只测了一次，无法估计多数请求的等待时间。
- **8T 的连续短对话。** 图9的独立版在 30 次请求中每次生成 2 个 token。首个 token 的中位耗时为 10623.506 毫秒，95 分位数为 10656.206 毫秒。总耗时的中位数和 95 分位数分别为 10755.880 和 10786.937 毫秒，平均每秒 0.186 个 token。大部分时间花在第一个 token 出现之前。该模型逐个处理提示词，缩短提示词是值得尝试的实验。

两组测试的模型、执行方式和样本数都不同。比较自己的结果时，固定提示词、模型和输出长度，分别测首个 token 和整次请求。8T 独立版生成 80 个 token 的一次请求耗时 225.071 秒，已经接近推理进程的 240 秒超时。这次实验里，网关和网页分别等待 270 秒和 300 秒。仅增加网页等待时间无法解决后端超时。

### 回答不符合要求时先查什么 {#验收方法}

两次板端实验各有 10 次短请求返回了「测试通过」。但在 20T 上，要求模型用中文介绍开发板时，也收到过英文道歉句。可以用下面的练习区分请求故障和内容错误。

从[对话练习包](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/00d1b11533bba4dcdac7439f9191fc5cae1b9128/case9)打开 `prompts.jsonl`，逐条复制 `message` 的内容到聊天框，等上一条回答结束再发送下一条。切换模型后清空对话，保持提示词顺序和生成参数不变。分别记录请求是否完成、回答是否符合要求。

1. **没有收到回答。** 网页打不开时检查地址和 `7865`。网页能打开却无法对话时，核对后端和模型是否就绪。接口返回 401 时检查密钥是否已导入。遇到 429 时等上一轮完全结束再发送。20T 曾因连续请求过密返回 429，拉开间隔后完成了短请求测试。
2. **回答突然停下。** 先找 `finish_reason`。20T 的 Qwen2-0.5B 在 8、16、32 个 token 时都触及上限，允许 64 个时写到 46 个就正常停止。8T 独立版在另一组测试中，允许 32 或 64 个时都写到 24 个便停止。若没有结束事件，再查进程和超时记录。
3. **文字异常或答非所问。** 出现 替换字符 `U+FFFD` 或多余的角色标记时先检查分词器、模板和解码。比较回答质量时，选 10 个相同问题，每题新建对话，用相同的生成上限。把截断的回答单独列出，请两位同学分别按相关性、事实性、流畅性和完整性给出 0、1、2 分，保留有分歧的原句。

## 扩展实验

### 麦克风和扬声器接在哪里 {#case9-voice}

如果希望开口提问、听到回答，先看麦克风接在哪台设备上。图10上排适合坐在电脑前的使用者，下排适合把开发板做成独立的语音终端。程序默认关闭语音。下面讲的是设计和检查方法，现有文字对话测试没有验证完整的语音问答。

![浏览器和板端两种模式各自的录音和播放设备](img9/voice.png){#fig:case9-voice .center width=140.1mm}

*图10　电脑与开发板分别负责录放音的两种方案*

**使用电脑的麦克风和扬声器。** 选择 `browser` 模式时，网页需要通过 HTTPS 等安全上下文取得麦克风权限。网页把录音整理成 16 kHz、单声道、16 位有符号整数的 WAV，经网页服务转交开发板的 `voice-agent`。语音识别（ASR）把问题转成文字，模型回答后由语音合成（TTS）读出来，电脑播放返回的音频。前面用 IP 地址打开的 HTTP 文字页面不能直接用于这项录音练习。

为什么网页要经服务转发？电脑浏览器里的 `127.0.0.1` 指电脑本身，只有开发板上的网页服务才能用本机地址访问板上的 `7862` 端口。网页不直接操作板上的声卡。

**使用开发板的麦克风和扬声器。** 在 `board` 模式下，板上的语音服务通过 Linux 音频接口 ALSA 读写设备，网页只显示状态和文字。在开发板上用 `arecord -l` 查看录音设备，用 `aplay -l` 查看播放设备，用 `id -nG` 核对用户组。摄像头有麦克风并不代表它带扬声器。

例如，20T 曾识别到一只支持 16 至 48 kHz、双声道、S16_LE 的 USB 摄像头麦克风。应先按设备支持的格式采集，再合并声道并重采样到 16 kHz。更换 USB 设备后重新查看编号。遇到权限不足时，请管理员核对音频设备权限，避免用管理员身份启动整个服务。

### 怎样避免机器人把自己的声音当成提问

![半双工语音问答中收音、识别、回答、播放与恢复收音的顺序](img9/turn.png){#fig:case9-turn .center width=98.5mm}

*图11　板端半双工语音问答的一个回合*

语音活动检测（VAD）用来判断说话的起止。人说话时常在句中停顿，等待静音的时间太短会截断问题，太长又会让人觉得反应迟钝。播放回答时暂停收音，等扬声器的回声消退再听下一句。这种收音和播放轮流进行的方式叫作半双工。

可以用同一句话做两次实验，一次连贯地说，一次在句中停顿。先检查转写文字是否完整，再听播放有没有回授。每次只改一个参数，例如静音等待时长。两种模式分别检查录音权限、播放设备和连续十轮对话。只看到设备名称，还不能说明录放音已可用。具体参数和设备记录见[语音实验方案](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case9/docs/08-board-voice-terminal-plan.md)。

### 给聊天程序增加一个模型

先核对新模型的来源、版本、使用许可、文件大小、SHA-256、分词器和对话模板，再在服务端的模型目录里声明适用芯片和运行环境。网页只选择已登记的模型，不能上传执行命令或指定任意本地文件。

实现 `BackendProvider` 时，用 `start()` 加载模型并初始化设备，用 `healthy` 和 `status()` 报告运行状态，`stream()` 逐步返回累计文字和 token 数，最后由 `close()` 释放资源。先检查 JSON 和 SSE 返回格式，再在目标板上复做短对话、长输出和人工内容检查。

回到开头的问题，网页上一次出现几个字，既取决于模型怎样分词，也取决于服务怎样传送回答。想知道模型何时开始回答，记录首个 token 的到达时间。想知道它有没有把话说完，结合结束原因读最后一句。
