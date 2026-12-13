---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "附录 6：昇腾310B调试插件"
---

<!-- _class: cover -->

# 附录 6：昇腾310B调试插件

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 开发板在线，为什么打不开掌纹识别页面？

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html">昇腾310B调试插件</a></div>

<!--
授课提示：让学生讨论重启能否修复旧书签。
-->

---

## 换了一间实验室，网页一直在等

上课前还能打开掌纹识别页面。换教室后，三位同学各带来一条线索。

- **“我一直用昨天的书签。”** 先把书签中的主机地址与当前开发板地址放在一起。
- **“可DSH里的绿灯亮着。”** 绿灯说明检查时能连到SSH端口，课程账号能否登录还要另查。
- **“设备报告里有Alarm。”** 先看采集时间。昨天的报告解释得了今天的请求吗？

<div class="callout">如果书签指向原来那间教室里的板，重启眼前的服务会怎样？<br>请先选一项不改动设备、又能区分原因的检查。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html">昇腾310B调试插件</a></div>

<!--
授课提示：让学生讨论重启能否修复旧书签。
-->

---

<!-- _class: visual -->

## 插件怎样把判断和操作分开？

![两端调试插件的工作方式](../appendix/img6/debug-design.png)

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-design">调试插件的分工</a></div>

<!--
授课提示：请学生指出两端都能做的事和需要现场确认的操作。
-->

---

## 一个摄像头问题，为什么要用几个工具？

> 插上摄像头以后，预览窗口一直是黑的。能帮我看看吗？

1. **先认设备。** 用 `ascend_probe` 核对目标板，避免拿另一台板的报告解释黑屏。
2. **再查条件。** 用 `ascend_board_exec` 做获准的只读查询，核对视频节点与格式。
3. **最后看画面。** 经确认后用 `ascend_camera_capture` 取一帧，请现场同学判断。

DSH 1.21.1和ChatGPT本机插件0.3.1各有15个同名技能、17个同名工具。

<div class="callout">技能安排检查顺序。若还没认清镜头对准哪里，就停在第二步。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-design">调试插件的分工</a></div>

<!--
授课提示：让学生说明同一个相机技能为何需要探测、只读查询和采集三个工具。
-->

---

## 在DSH里选对设备

> 帮我把课程仓库里的昇腾310B调试插件装到DSH桌面版。保留原来的配置，先离线试一下。

**安装后重启DSH。** 准备上板时，从左侧开发板记录选中老师分配的设备。

- 看“开发板记录”，核对身份和地址。地址相同，设备却可能已经换过。
- 在“概览”刷新系统信息，对照芯片型号和本次检测时间。
- 若要查摄像头，再刷新“摄像头”分区。系统报告和相机报告可能来自不同时间。

<div class="callout">刚选中一台新板，右侧却显示昨天的报告。你会用哪两个信息确认报告属于这次实验？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-install">安装与试用</a></div>

<!--
授课提示：提醒学生历史报告的日期可能早于本次实验。
-->

---

## 在ChatGPT中先读一条旧记录

> 帮我装好项目里的昇腾310B调试插件。先读同学发来的记录，别连开发板。

在能访问课程仓库的ChatGPT桌面端或Codex里启用插件。新建对话，展开工具调用。

1. **核对输入。** 找到刚才提供的那行文字，看看助手有没有换成另一份记录。
2. **核对来源。** 返回的 `rawText` 表示解析已有文本，无法说明设备今天的状态。
3. **核对连接方式。** 本机标准输入输出通道（stdio）有17个工具，HTTP入口有5个。

<div class="callout">普通聊天也能解释告警。要确认插件参与了检查，请找出这次调用的输入和返回结果。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-install">安装与试用</a></div>

<!--
授课提示：请同学说说技能与工具的区别。
-->

---

## 从昨天的日志切换到今天的现场

> 我现在能登录实验室的板了。先帮我核对目标，等我确认后再读这台板的当前信息。

**在ChatGPT中**，核对本机配置里的目标名称、主机、端口和工作目录。只读探测后，检查返回的设备身份和型号。如果来源仍是 `rawText`，读到的还是旧记录。

**在DSH中**，选中同一台板，刷新“概览”。对照两份报告的检测时间、型号和设备身份。

<div class="callout">两份报告都写着310B4，能认定是同一台板吗？<br>型号只能区分产品，认设备还得回到实验室的设备记录。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-install">安装与试用</a></div>

<!--
授课提示：不在对话中提供密码和私钥。
-->

---

## 五个只读工具，分别回答什么问题？

同学发来一段启动异常。先判断哪些问题能从手头材料回答，哪些需要连接开发板。

| 读者的问题 | 查看调用记录 | 重点读哪一项 |
| --- | --- | --- |
| 这是哪种芯片？ | `ascend_probe` | 记录来源、型号、档位 |
| 运行案例4还缺什么？ | `ascend_check` | 未采集项与已确认缺项 |
| 从哪里开始查？ | `ascend_debug_plan` | 首个排查方向与理由 |
| 哪个程序启动服务？ | `ascend_sample_index` | 对应案例与程序入口 |
| 现在谁在监听端口？ | `ascend_board_exec` | 目标板上受限查询的返回值 |

<div class="callout">只拿到昨天的日志，能回答最后一个问题吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：名称用于读懂调用记录，学生直接用自然语言提问。
-->

---

## 确认前，先看摄像头会拍什么

> 先给我看设备、格式和图片的保存位置，别急着拍。

| 要核对的内容 | DSH | ChatGPT本机插件 |
| --- | --- | --- |
| 拍哪台设备 | 左侧选中的板、相机节点 | 预览返回的目标和设备参数 |
| 怎样采集 | 在任务中核对格式和尺寸 | 对照预览与MCP确认表单 |
| 拍完查什么 | 打开采集结果，核对画面 | 核对文件、实际帧尺寸与内容 |

确认现场允许拍摄，镜头对准非个人测试物。完成后释放设备。

<div class="callout">ChatGPT的预览编号由助手传递，五分钟内有效。换设备、改参数或重启插件后要重新预览。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：由助手传递编号，用户核对操作范围。
-->

---

## 为什么答应了拍照，却没有照片？

> 我已经说了“可以拍”，为什么返回的只有一个文件名？

**先数工具。** 只有5项时，核对是否连到了HTTP入口。这个入口不能拍照。

**再看预览。** 本机插件的十二项受控操作都需要本人通过MCP表单确认。客户端不支持表单时，只能预览。取消、拒绝或超时后，若要再试就重新预览。

**最后看结果。** 如果已经确认，检查采集是否成功、文件是否保存。

<div class="callout">预览里写的是计划保存的位置。请找出实际返回的测试帧，再判断镜头里有什么。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：让同学分别指出预览编号、本人确认和返回帧各能说明什么。
-->

---

## 换教室后，怎样找回原来的开发板？

> 我怕连错板，先用已有记录帮我认一下，别改登录配置。

**从局域网找。** 在获准的实验网段用 `ascend_discover` 查找候选设备，再与实验室的设备记录核对。不要只凭昨天的地址认板。

**从串口核对。** 已接好串口时，用 `ascend_serial_probe` 读取主机和网络信息。若只缺一项信息，用 `ascend_serial_exec` 补查一条允许的只读查询。

<div class="callout">只有管理者批准修改登录方式后，才考虑用<code>ascend_ssh_key_setup</code>配置公钥。先核对目标账号和变更预览，密码与私钥留在本机。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：比较DSH面板与ChatGPT的本机串口配置。
-->

---

## 测试音听得见，为什么回放还是无声？

先确认现场允许录音和播放。用同一台输出设备，把声音从哪里来、到哪里去分开查。

1. **先听输出。** 用 `ascend_speaker_test` 播放测试音，请现场人员指出声音从哪里传来。
2. **再看输入。** 用 `ascend_microphone_record` 录制短音频，检查时长、峰值和样本是否全零。
3. **最后回放。** 用 `ascend_play_recording` 回放刚才的录音。若录音全零，先查输入源。

<div class="callout">换成相机也一样。用<code>ascend_camera_capture</code>采集一帧，先核对实际尺寸，再请现场同学辨认画面中的测试物。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：在DSH面板核对输入与输出设备，在ChatGPT中读录音统计。只讨论模拟情形，不自动开启麦克风。
-->

---

## 运行一次案例，要留下哪些结果？

先用只读工具核对入口和环境。以下操作按需选择，执行前分别核对影响。

- **运行样例**　`ascend_board_run` 先预览工作目录和输入，执行后查退出状态、日志与输出。
- **获取模型**　`ascend_model_download` 先核对来源和版本，完成后查文件大小与校验值。
- **安装系统包**　`ascend_apt_install` 只安装获准的软件包，装完还要复查原故障。
- **保存截图**　`ascend_ui_capture` 在电脑上打开指定网址，核对本机保存的图片。

<div class="callout">服务说找不到Python模块。先查服务用了哪个解释器，仅凭这句话还不能判断缺少系统包。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-tools">调试工具</a></div>

<!--
授课提示：区分只读查询与需要写入的操作。
-->

---

## 只有这一行，够不够？

模拟记录　`310B4 Health: Alarm`

> 同学说程序没跑起来。这一行能告诉我们原因吗？还得找什么？

- **从原文读到**　芯片型号为310B4，记录中出现了Alarm。
- **从型号推断**　对应8T档位。这里没有测量程序速度。
- **仍然缺少**　驱动与CANN版本、PyACL导入结果、程序最早的异常。

<div class="callout">两端都只读这段文本。同学昨天的报错，不能用眼前另一块板的环境报告补齐。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-alarm">离线分析告警</a></div>

<!--
授课提示：这是一行模拟信息。
-->

---

## 保留Alarm，只改型号，结果怎样变化？

把三行模拟记录分别交给DSH解析程序和ChatGPT只读工具，离线重放。

| 模拟型号 | DSH解析 | ChatGPT解析 |
| --- | --- | --- |
| 310B4 | 8T，告警 | 8T，告警 |
| 310B1 | 20T，告警 | 20T，告警 |
| Ascend910B | 档位未知 | 未给出档位 |

前两组有告警，仍缺少环境信息。第三组超出本插件范围。

<div class="callout">8T和20T的记录分开保存。超出插件范围，不能据此判定设备故障。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-alarm">离线分析告警</a></div>

<!--
授课提示：范围外只说明当前插件不适用。
-->

---

## 第一条异常把问题缩小到导入阶段

`ModuleNotFoundError: No module named 'acl'`

> 在终端里明明能导入acl，为什么启动网页服务又找不到？

| 先比较 | 终端里看什么 | 服务端看什么 |
| --- | --- | --- |
| Python解释器 | 当前解释器的完整路径 | 启动脚本实际调用的路径 |
| CANN环境 | 当前会话加载了什么 | 启动服务的会话是否加载 |
| 模块来源 | 是否从个人目录导入 | 课程环境隔离个人包后能否导入 |

<div class="callout">课程案例使用ascend环境和Python 3.9.25。程序在导入时已经退出，换模型或调阈值都检验不了这个问题。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-alarm">离线分析告警</a></div>

<!--
授课提示：不要用新开的终端代替已经退出的进程。
-->

---

<!-- _class: visual -->

## 沿着请求找出最早失败的一步

![服务排查流程](../appendix/img6/service-check.png)

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：向右转时先查清原因，左侧向下才继续。
-->

---

## 串口读到地址，为什么仍连不上？

> 帮我看看最近一次串口记录，找出最先失败的那一步。别把地址贴出来。

1. **串口打不开。** 先核对选中的端口和占用情况。此时还没有读到设备信息。
2. **串口能读到地址。** 对照本机所在网络和目标板当前地址，再核对SSH端口是否可达。
3. **端口可达，登录失败。** 转查账号与认证方式。不要把密码或私钥发到对话里。

DSH中对照“串口记录”的时间。ChatGPT中核对本机指定的串口是否连接了这块板。

<div class="callout">如果记录最后一行写的是“用户取消”，哪一步还没有完成？这能证明开发板发生了故障吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：本机取消操作不能证明板卡发生故障。
-->

---

## 端口号相同，为什么教室里的电脑打不开？

假设两次查询都有7860。先看冒号左边的监听地址。

- `127.0.0.1:7860`　只接受板内回环连接，教室里的电脑无法直接访问。
- `0.0.0.0:7860`　监听本机所有IPv4接口。浏览器应使用开发板的实际地址。

**DSH**　刷新设备报告，把当前地址、监听列表和案例启动记录放在一起。

**ChatGPT**　查同一目标的TCP监听列表。列表中没有进程名，还要查启动日志。

<div class="callout">监听端口只能说明有程序在接收连接。怎样确认它就是刚启动的掌纹识别服务？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：说明回环接口的可达范围。
-->

---

## 页面打开了，怎样证明这次用了NPU？

让同学在页面上提交一张课程测试图。沿着同一次请求，逐层核对证据。

| 看到的结果 | 能说明什么 | 还不能说明什么 |
| --- | --- | --- |
| 首页出现 | 浏览器取得了页面资源 | 后端接口可用 |
| 健康接口返回 | 服务处理了这类请求 | 目标模型已执行 |
| 识别接口收到图片 | 请求到达服务 | 推理已经完成 |
| 同一次请求有NPU执行记录和对应输出 | 这一次模型执行完成 | 整个数据集的识别准确率 |

<div class="callout">如果前三项都有，第四项缺失，先找这次请求的第一条异常。现有材料最多支持写到哪一步？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：请同学说明静态页面和推理请求的差别。
-->

---

## 让DSH先展示运行计划

> 先告诉我会用哪块板、哪个模型和哪份样例，结果存在哪里。等我看过再跑。

**从DSH任务预览里找出三项信息。**

1. 所选设备和档位是否与本组实验一致？模型版本能否对应这块板？
2. 是否使用课程的ascend环境？任务会在哪个工作目录运行？
3. 是否只用一张非个人测试图？生成文件会不会覆盖上次结果？

> 这次预览没问题，只跑这一张。把对应的设备执行记录和输出找给我看。

<div class="callout">预览只能说明即将执行什么。运行后，把实际输出与预览列出的目标文件逐一对照。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：预览不产生推理结果。
-->

---

## 让ChatGPT核对这一次推理

> 早上的启动信息和刚才的请求混在一起了。哪几行能说明这张图真的跑过模型？

用与DSH练习相同的板、模型和测试图。核对任务预览，在MCP表单中确认一次执行。

- **找请求。** 用提交时间或请求标识找到这次输入，排除早上的模型初始化记录。
- **找执行。** 核对实际加载的模型、执行设备和本次调用的返回状态。
- **找输出。** 把返回内容与这张测试图对应起来，检查是否误用了上次保存的结果。

<div class="callout">若只找到“模型加载成功”，请助手明确指出还缺哪一次执行记录，不要据此写成推理通过。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：一次性预览编号五分钟有效。参数变化后须重新预览。
-->

---

## 一张测试图，可以支持哪些结论？

> 模型已转换成功，推理速度很快，识别也很准。

请把这句话拆开。每多写一个结论，就要能指明它依据哪份材料。

1. **转换成功**　查转换命令、退出状态和可核对的OM产物。
2. **推理完成**　把输入、模型、NPU执行记录与对应输出连起来。
3. **比原来快**　说明计时范围和预热次数，按相同条件重复测量，比较两组结果。
4. **识别准确**　列出标注数据、样本数量和评价方法，给出实际指标。

<div class="callout">8T的转换记录和20T的运行截图能写成同一次实验吗？两档记录要分开保存。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-request">沿着请求查找故障</a></div>

<!--
授课提示：强调本次请求与历史日志的区别。
-->

---

## 服务已经报错，页面为什么还在转圈？

> 只改这条提示。请求没回来时继续等，失败后告诉我，下一次成功时把旧提示清掉。

在DSH和ChatGPT的本地工作区中，按同一顺序模拟三种响应。先观察原页面，再改动提示。

1. **暂不返回。** 页面应显示“正在识别”。检查它有没有把上一次的结果当成这次结果。
2. **返回失败。** 等待应结束。向用户说明本次失败，详细错误留在后台日志中。
3. **再次提交并成功。** 新结果应替换旧提示。检查成功和失败是否同时出现。

<div class="callout">为什么还要做第三步？只测试失败，看不出错误提示会不会留到下一次请求。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-delivery">交付一次改动</a></div>

<!--
授课提示：本机检查只说明页面怎样处理模拟响应。
-->

---

## 同一份页面改动，怎样在两端复查？

| 环节 | DSH | ChatGPT本机工作区 |
| --- | --- | --- |
| 上板前 | 在面板核对目标板和当前版本 | 对照发布清单核对产物与目标环境 |
| 部署时 | 授权后按部署流程更新，保留可恢复版本 | 由获授权人员部署，复核实际资源 |
| 启动后 | 查看启动任务和同一次请求的日志 | 确认任务预览后运行样例，对照日志和页面 |

两端都要确认浏览器加载了新版资源。请现场同学观察失败提示和下一次成功后的页面。

<div class="callout">没有获准使用的失败样例时，报告中分开写清“本地模拟已验证”和“板上失败提示待验证”。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-delivery">交付一次改动</a></div>

<!--
授课提示：没有可控失败样例时，只能记录模拟测试结果。
-->

---

## 十五个技能怎样选？先找程序停在哪一步

两端技能名都以 `ascend310b-` 开头。下表省略前缀，按手头线索选择。

| 线索 | 先用哪些技能 | 要回答的问题 |
| --- | --- | --- |
| 接手一份旧报告 | `debug`、`npu-arch` | 属于哪块芯片，先查哪一层？ |
| 换板后无法复现 | `env-check`、`case-testing` | 环境、版本和输入是否相同？ |
| 初始化失败 | `cann-development`、`runtime-debug` | 最先失败的是哪一步？ |
| 进程突然退出 | `crash-debug` | 退出前执行到了哪里？ |
| 核对接口 | `code-review`、`api-best-practices` | 参数和资源使用是否正确？ |
| 排查并行任务 | `sync-audit` | 读写顺序和等待条件是否正确？ |

<div class="callout">读到模块导入异常时，先查解释器。若进程突然中断却没有异常信息，再追查退出前的调用。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-skills">调试技能</a></div>

<!--
授课提示：让学生区分模块导入失败和进程崩溃。
-->

---

## 有了输出，下一步该看什么？

剩下五个技能分别处理画面、声音、数值和耗时。先把“结果不对”说得更具体。

- **有设备名，没画面。** 用 `camera-debug` 核对相机身份、格式和实际返回帧。
- **录音几乎全零。** 用 `microphone-debug` 查输入源、时长与峰值。
- **录音有信号，回放无声。** 用 `speaker-debug` 单独测试输出设备。
- **同一张图算出的结果不同。** 用 `precision-debug` 比较预处理和对应输出。
- **结果正确，画面很慢。** 用 `msprof` 分析已有的设备侧性能记录。

<div class="callout">缺少录音或性能记录时，先说清要补什么。仅凭技能名称无法判断测试结果。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-skills">调试技能</a></div>

<!--
授课提示：说明技能名称与实际执行采集的工具有什么区别。
-->

---

## 重新插拔后，摄像头没有画面

> 先看看有哪些设备，哪台支持上次用的分辨率。暂时别拍照。

| 检查顺序 | DSH | ChatGPT本机插件 |
| --- | --- | --- |
| 认设备 | 刷新“摄像头”分区，查看设备信息 | 只读核对设备列表与视频节点 |
| 查格式 | 对照支持的格式和设备占用情况 | 比较支持格式、当前格式与目标尺寸 |
| 取一帧 | 核对预览后采集，查看实际画面 | 通过表单确认后，核对帧尺寸和内容 |

取景范围只放非个人测试物。结束后释放设备，再检查能否重新打开。

<div class="callout">可见光和红外相机重新插拔后，可能先后占用同一个设备编号。只记住编号会漏掉什么？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-skills">调试技能</a></div>

<!--
授课提示：同一个设备编号可能对应另一台相机。
-->

---

## 推理只用10毫秒，为什么画面落后两秒？

**课堂假设**　给同一帧打时间戳。下面的数值用于练习计算，不代表板端实测性能。

| 采集完成 | 开始预处理 | 开始推理 | 推理结束 | 画面显示 |
| ---: | ---: | ---: | ---: | ---: |
| 0毫秒 | 1960毫秒 | 1975毫秒 | 1985毫秒 | 2000毫秒 |

推理耗时 **1985 − 1975 = 10毫秒**。采集后到开始预处理却隔了 **1960毫秒**。

先用固定图片做对照，检查实时画面是否在排队等待上一帧。

<div class="callout">即使把推理耗时减半，在其余时间不变的条件下，这一帧也只会提前5毫秒显示。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-skills">调试技能</a></div>

<!--
授课提示：按同一时钟计算四段耗时，依次为1960、15、10、15毫秒。只有设备执行耗时占主要部分时，再用msprof分析。
-->

---

## 三次都说“打不开”，先查的地方一样吗？

把三份脱敏记录分别交给两端。每次只请助手提一个检查建议，并说明理由。

**甲组换了实验室，书签还是旧的。** 先比较两个地址。重启服务能改掉旧书签吗？

**乙组地址相符，服务进程已退出。** 查退出前的第一条异常。调识别阈值有用吗？

**丙组能打开页面，提交图片才报错。** 先根据提交时间找出这次请求，再查输入内容和执行日志。页面上的提示能对上哪一条异常？

<div class="callout">如果三次都建议重启，说明技能忽略了已有线索。下一版应补上哪些判断条件？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-improve">改进调试插件</a></div>

<!--
授课提示：让学生各自提出一次能区分故障的检查。
-->

---

## 应该改技能、解析程序还是工具？

同学说“摄像头只出了第一帧”。把相机对准静止物体，连续两帧看起来也可能完全相同。

**有时间记录，助手却只看画面。** 改技能，要求它先比较两次采集的时间和帧序号。

**日志时间不同，报告却显示相同。** 查解析程序。保留两条原始记录，修改后重放，核对报告是否保留了时间差。

**日志根本没记逐帧时间。** 先让采集程序记录时间。经常需要复查时，再考虑增加只读查询。

<div class="callout">给助手多加一个拍照工具，能解释昨天那两帧为什么相同吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-improve">改进调试插件</a></div>

<!--
授课提示：让学生举出一个无需新增工具就能改进的例子。
-->

---

## 同一个模块名，加上引号还认得出来吗？

把三条文本分别交给已安装插件的排查计划函数。不指定排查方向，也不连接开发板。

| 输入的异常文本 | DSH命中条目 | ChatGPT排查起点 |
| --- | --- | --- |
| `No module named acl` | PyACL导入失败 | CANN环境 |
| `ModuleNotFoundError: No module named 'acl'` | PyACL导入失败 | CANN环境 |
| `No module named "acl"` | PyACL导入失败 | CANN环境 |

**离线重放结果**　三种写法的模块名都是acl，两端都从CANN环境开始排查。

<div class="callout">如果程序只找连续出现的文字“No module named acl”，哪两条会被漏掉？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-plan-test">模块名对照实验</a></div>

<!--
授课提示：在两端分别输入原始报错和简写，不预先指定方向。请学生解释导入失败发生在模型执行之前。
-->

---

## 模块名多了几个字母，还能沿用同一判断吗？

保留报错形式，换掉模块名。用同一组输入检查两端是否把别的包误认为PyACL。

| 输入 | DSH是否命中PyACL | 两端排查起点 |
| --- | --- | --- |
| `No module named acl` | 是 | CANN环境 |
| `No module named aclruntime` | 否 | 默认设备层 |
| `No module named 'numpy'` | 否 | 默认设备层 |

默认起点不能证明设备有故障。先核对完整模块名与启动解释器，再决定要补查什么。

<div class="callout">两端共用匹配规则。更新后既要重放带引号的acl，也要重放这两条不应命中的对照记录。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-plan-test">模块名对照实验</a></div>

<!--
授课提示：在DSH修改匹配规则，同步到ChatGPT插件，分别用两端的排查计划复测。
-->

---

## 下一次排错，怎样判断改进有用？

用新对话把相同的脱敏记录交给两端，先离线重放，再按需上板复验。

| 比较什么 | 怎样记录 | 哪种情况值得继续改 |
| --- | --- | --- |
| 定位时间 | 从提出问题到指出最早失败位置 | 回答很快，却指错了步骤 |
| 重复采集 | 统计重复索取同一份材料的次数 | 已有启动日志，仍反复要求重跑 |
| 多余操作 | 对照每次操作解决了什么疑问 | 书签地址有误，却建议修改服务 |

<div class="callout"><strong>回到开头的旧书签。</strong> 让助手先解释绿灯能证明什么，再提出一次足以区分原因的检查。<br>最后由现场同学打开正确地址，验证页面和实际请求是否恢复。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix6.html#src-appendix-appendix6-improve">改进调试插件</a></div>

<!--
授课提示：请学生说明哪些现场判断仍然要由人负责。
-->
