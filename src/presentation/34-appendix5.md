---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "附录 5：昇腾310B写作插件"
---

<!-- _class: cover -->

# 附录 5：昇腾310B写作插件

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 一份检查通过的实验记录，为什么还会写错？

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html">昇腾310B写作插件</a></div>

<!--
授课提示：先让同学辨认第五根柱子与虚线。
-->

---

<!-- _class: visual -->

## 图上的35分钟和36分钟分别表示什么？

![五天的学习时长与平均线](../appendix/img4/study-minutes-mean.png)

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html">昇腾310B写作插件</a></div>

<!--
授课提示：先让同学辨认第五根柱子与虚线。
-->

---

## 一份记录里的三处问题，分别要查什么？

> 这份记录的图打不开，平均值好像也不对。你能帮我找到原因吗？

| 读到的内容 | 回到哪里查 | 判断依据 |
| --- | --- | --- |
| 一级标题下面直接出现三级标题 | 文稿大纲 | 中间缺少哪一级？ |
| 插图位置只剩下文字说明 | 文稿所在目录 | 引用的文件名和实际文件名相同吗？ |
| 五天的平均值写成了35分钟 | 五天的原始数据 | 把五个数相加，再除以记录天数 |

<div class="callout">如果只把文稿发给助手，哪两项还需要补交材料？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html">昇腾310B写作插件</a></div>

<!--
授课提示：区分文件检查和独立复算。
-->

---

<!-- _class: visual -->

## 技能说明怎样写，工具负责逐项查

![两种工作区中的审校步骤](../appendix/img4/writing-review.png)

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-design">写作插件的分工</a></div>

<!--
授课提示：以图片路径为例说明什么可以反复自动执行。
-->

---

## 写作插件怎样分工？

假设学生看完柱状图，仍然说不出第二根柱子为什么变色。

- 先看图还是先读程序？教学技能帮助组织讲解。
- 图片引用能打开吗？工具逐项查文件。
- 换一组数据，学生能预测颜色吗？请读者试一试。

**两端怎样配合这套教材？**

DSH写作套件1.3.0配合课程仓库的17个写作技能。ChatGPT写作插件2.2.0另有一个总入口。

<div class="callout">试着把“请润色这段话”换成“让学生读完以后能预测下一根柱子的颜色”。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-design">写作插件的分工</a></div>

<!--
授课提示：把教学选择、程序检查和人的判断分开。
-->

---

## 在DSH里启用写作套件

在DSH桌面版打开Ascend310目录，查看插件页面。

> 帮我装好课程配套的DSH写作套件，保留原来的配置。装好后看看能不能检查实验记录。

重启DSH，打开课程仓库。先找三套Marp模板，再试一次记录检查。

- 在“分部进度”中找到附录5，再从“问题清单”返回具体文稿。
- 如果能找到模板却不能检查记录，核对桌面套件是否启用。
- 如果能检查记录却找不到模板，核对当前打开的课程目录。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-install">安装与试用</a></div>

<!--
授课提示：使用预装环境的同学直接检查工具。
-->

---

## 在ChatGPT或Codex中试用

在能访问本机文件的工作区打开课程仓库。

> 帮我装好仓库里的昇腾310B写作插件，再看看附录4的图片能不能找到。先别改原文。

查看调用记录，核对文件路径。整个附录目录的统计数不能直接算在附录4名下。

**假设返回了三条图片问题，怎样判断哪条与附录4有关？**

1. 按文件名筛选，排除附录索引和其他附录的结果。
2. 根据行号找到原文，从这份文稿所在目录查找图片。
3. 打开图片核对图意。能打开文件，只能说明路径有效。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-install">安装与试用</a></div>

<!--
授课提示：请学生找到实际检查范围。
-->

---

## 动笔前先看哪些材料？

在DSH侧栏查看分部进度和问题清单。在ChatGPT中展开工具记录，核对目录与检查范围。

- `ascend310b_writing_progress` 统计文稿、插图和代码块。
- `ascend310b_writing_toolchain` 检查本机构建依赖。

有三张图就能证明一个概念讲清楚了吗？

<div class="callout">备课时试着拿掉图注，只给同学看柱状图。他能说出虚线的含义和单位吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-tools">写作工具</a></div>

<!--
授课提示：两端共有12个教材与绘图工具，ChatGPT另有后台任务管理。
-->

---

## 正式教材和练习记录怎样检查？

- `ascend310b_writing_audit` 检查教材标题、链接、图片与目录。
- `ascend310b_writing_record_audit` 只查指定的临时实验记录。
- `ascend310b_writing_style` 标出值得复读的措辞。

读到“显著提速”，你会请作者提供什么材料？

> 请把修改前后的测试记录放在一起。两次用的是同一块板、同一个模型和同一组输入吗？

<div class="callout">只有一份运行记录时，可以写明本次耗时。要判断是否提速，还缺同条件下的对照数据。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-tools">写作工具</a></div>

<!--
授课提示：请学生解释为什么练习记录不用登记在教材目录里。
-->

---

## 用DSH从程序写出两份稿件

打开练习副本，找到求平均值、比较颜色和保存图片的语句。

> 给学生讲讲第五天为什么没换色。再给助教写一份换数据出图的说明。

打开两份文稿，核对程序引用和图片位置。

**学生稿**　“程序先算出五天的平均值，再把每一天的时长与它比较。第五天只有35分钟，低于36分钟，所以仍是灰蓝色。”

**助教稿**　“修改时长列表，保留天数与标签的对应关系。运行后按保存路径找新图。”

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-draft">教材和使用说明</a></div>

<!--
授课提示：让同学先看教材第一段，再找助教说明中的输出路径。
-->

---

## 用ChatGPT从图片写出两份稿件

在启用插件的本地工作区打开另一份副本。

> 先读图，再看程序。给学生解释第五天的颜色，教助教怎么重画这张图。

检查本地文件变更。让插件查图片链接，再看图注是否与数据相符。

**从图里能读出什么？** 第二天和第四天的柱顶越过虚线，两根柱子都变成深绿色。

**还得回到程序查什么？** 五天中没有一天恰好是36分钟。相等时会换色吗？

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-draft">教材和使用说明</a></div>

<!--
授课提示：强调只看图无法判断恰好等于平均值的情形。
-->

---

## 交换稿件，看看读者在哪一步停下

把学生稿和助教稿分别交给没看过程序的同学。作者先听，不补充说明。

| 读者的任务 | 实际遇到的困难 | 回到稿件补什么 |
| --- | --- | --- |
| 预测30分钟那根柱子的颜色 | 只知道超过平均值会变色 | 说明相等时走哪条分支 |
| 换成20、30、40分钟重新出图 | 换了数据，横轴仍是五天 | 交代标签和数据如何对应 |
| 找出刚生成的图片 | 打开了昨天保存的旧图 | 交代工作目录和输出位置 |

<div class="callout">改完只交回修订稿，让同学再做一次。哪一步仍需要作者在旁边解释？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-draft">教材和使用说明</a></div>

<!--
授课提示：比较两端生成的材料能否支持同一组任务。
-->

---

## 故意写错一次

在仓库的临时练习目录里放入图片 mean.png 和一份记录。

- 第1行写一级标题“五天的学习时长”。
- 第3行用三级标题写“计算结果”。
- 第5行写“五天的平均学习时长是35分钟。”
- 第7行插图时写成 mean-old.png。

<div class="callout">保留原稿。先让助手指出行号和原因，再只改标题和图片路径，暂时别动35分钟。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-record">实验记录审校</a></div>

<!--
授课提示：各行之间留一行空白。
-->

---

## 第一次检查找到了什么？

> 为什么这份记录的图显示不出来？顺便看看标题层次，先别改。

| 位置 | 工具报告 | 原稿 | 修订稿 |
| --- | --- | --- | --- |
| 第3行 | 警告 | 三级标题“计算结果” | 二级标题“计算结果” |
| 第7行 | 错误 | `mean-old.png` | `mean.png` |

修订后，打开文稿能看到柱状图，大纲里“计算结果”也排在了主标题下面。

<div class="callout">回看第5行。我们改动过“平均每天35分钟”这句话吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-record">实验记录审校</a></div>

<!--
授课提示：请同学预测修订后还会报告几个问题。
-->

---

## 五天的平均值是怎样算出来的？

> 这五天分别是25、40、30、50、35分钟。你算出来和记录里写的一样吗？

|  | 第一天 | 第二天 | 第三天 | 第四天 | 第五天 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 学习时长（分钟） | 25 | 40 | 30 | 50 | 35 |
| 比平均值多几分钟 | −11 | +4 | −6 | +14 | −1 |

五天合计180分钟，平均每天 **180 ÷ 5 = 36分钟**。第二天和第四天超过平均值。

<div class="callout">再验算一次。超过平均值的部分合计18分钟，低于平均值的部分恰好也差18分钟。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-record">实验记录审校</a></div>

<!--
授课提示：指出35来自第五天。
-->

---

## 三份练习稿的实测结果

| 练习稿 | 错误 | 警告 | 记录中的平均值 |
| --- | ---: | ---: | ---: |
| 原稿 | 1 | 1 | 35分钟 |
| 修正路径和标题 | 0 | 0 | 35分钟 |
| 再修正计算结论 | 0 | 0 | 36分钟 |

DSH和ChatGPT的记录检查工具逐份给出相同结果。后两份仍要核算数字。

<div class="callout">比较后两行。工具报告相同，结论却差一分钟。哪一列要单独计算？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-record">实验记录审校</a></div>

<!--
授课提示：工具提供错误和警告，平均值由人另行核算。
-->

---

## 同一份代码，读者想知道什么？

- 初学者读PyACL程序，先弄清创建上下文的作用。
- 跟做案例的同学想知道从别处启动脚本后，图保存在哪里。
- 接手掌纹识别服务的同事要核实监听地址和端口。

> 请对照程序入口解释监听地址和端口，先不要启动服务。

<div class="callout">源码里写着默认端口7860。若启动时另传了端口号，操作手册该教人从哪里确认当前地址？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-readers">面向不同读者写作</a></div>

<!--
授课提示：打开案例4的app.py，看参数定义与实际运行的区别。
-->

---

<!-- _class: visual -->

## 恰好等于平均值时走哪条路？

![按平均值选择颜色](../appendix/img5/mean-colors.png)

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-diagram">程序流程图</a></div>

<!--
授课提示：用20、30、40三个数沿图走一遍。
-->

---

## 图形布局和模型结构要分开查

`ascend310b_writing_neural_diagram_audit` 检查TikZ网络框图的连线、文字框和布局记录。

连线没有碰到文字，网络仍可能少了一条支路。请回到源码、配置或ONNX核对。

普通DOT流程图按判断条件和箭头逐步推演。

**用上一页的流程图试一次。** 输入20、30、40分钟，平均值为30。沿着判断框走三次，检查通向“是”的箭头被走了几次。

<div class="callout">把“大于”改成“大于等于”，图形布局没变。哪个输入能暴露这个错误？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-diagram">程序流程图</a></div>

<!--
授课提示：请同学区分几何布局和网络语义。
-->

---

## 同一张图，三种阅读环境

| 成品 | 工具能检查什么 | 读者还要试什么 |
| --- | --- | --- |
| 网页 | `ascend310b_writing_page_layout` 比较宽屏和窄屏 | 手机竖屏能读清坐标轴吗？ |
| 印刷稿 | `ascend310b_writing_render` 查缺字与引用 | 图注和图在同一页吗？ |
| 课件 | `ascend310b_writing_deck_render` 查裁切和图片加载 | 后排能分清柱顶和虚线吗？ |

把柱状图和流程图缩成一样宽，坐标刻度往往比流程框里的字更难读。

<div class="callout">试印时按实际大小看最小的刻度。投影时请最后一排同学读第五天的时长。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-tools">写作工具</a></div>

<!--
授课提示：让学生举出工具无法替读者决定的问题。
-->

---

## 构建任务走到哪一步了？

`ascend310b_writing_build` 默认先检查构建条件。确认启动后，记下这次任务的编号。

| 要做的事 | DSH | ChatGPT |
| --- | --- | --- |
| 查看运行进度 | `job_output` | `ascend310b_writing_build_status` |
| 停止指定任务 | `job_kill` | 用同一状态工具指定停止操作 |

**任务结束后再查成品。** 打开新生成的PDF，搜索刚修改的小节，核对图表和分页。

<div class="callout">上次的PDF还在目录里。这次只做了预检，能用它说明刚改的表格没有跨页吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-tools">写作工具</a></div>

<!--
授课提示：核对任务编号，区分预检、实际构建和旧产物。
-->

---

## 本地页面改了，线上为什么没变？

发布前，用 `ascend310b_writing_push_check` 核对提交内容和链接。作者还要看本地预览。

发布后，用 `ascend310b_writing_ci` 查看Pages构建记录，确认运行的是哪次提交。

这两个工具都不会替作者推送。

**例子**　本地标题已经改成“平均每天36分钟”，线上仍是35分钟。

1. 在提交记录中找到改动这一行的版本，核对线上构建采用的版本。
2. 若版本不同，先查发布进度。若版本相同，再查生成的网页和浏览器缓存。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-tools">写作工具</a></div>

<!--
授课提示：先确认线上版本，再定位构建失败。
-->

---

## 先听读者怎么问，再选择写作技能

同样一句“这个案例看不懂”，追问一句，就能知道应当改哪里。

| 读者接着说 | 先请助手做什么 | 怎样确认改好了 |
| --- | --- | --- |
| 为什么这根柱子变色？ | 用三个数解释判断条件 | 能预测换数据后的颜色 |
| 图片到底存在哪里？ | 对照保存语句写操作说明 | 从另一个目录启动也能找到图 |
| 手机看不清那条线 | 对照原图和网页显示宽度 | 在手机上读出第五天的时长 |

<div class="callout">如果学生能找到图，也能读清数字，却把35分钟当成平均值，应该先改哪一段讲解？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-skills">按任务选择技能</a></div>

<!--
授课提示：请同学先区分读图、操作和显示问题，再翻到下一页选择技能。
-->

---

## 怎样找到对应的写作技能？

技能名使用 `ascend310b-` 前缀。ChatGPT可以从 `writing-suite` 进入。

- `curriculum-planning` 安排先修知识，`tutorial-writing` 组织学习任务。
- `writing-theory` 解释概念，`writing-case` 组织案例。
- `writing-academic` 核对技术表述的前提和结论。

**把“学习时长统计”排成一节课。** 先确认学生学过列表和循环，再让他算平均值、按条件选色，最后换数据检验。

<div class="callout">若学生会算平均值，却从没学过条件判断，哪一步需要先补一个小例子？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-skills">按任务选择技能</a></div>

<!--
授课提示：请同学根据读者的困难选择技能。
-->

---

## 操作手册、接口说明与插图

- `writing-docs` 写运行手册，`code-docs` 说明接口。
- `patent-disclosure` 用于另有需要的技术交底。
- `diagram-design` 先确定图意，`writing-dot` 绘制流程图。
- `writing-network-diagrams` 核对拓扑，`writing-neural-diagram` 处理TikZ框图。

**同一处修改会影响哪些稿件？** 假设绘图函数新增了一个可选的输出目录参数。

<div class="callout">接口说明要写参数的默认值，操作手册要告诉助教未指定目录时去哪里找图。条件判断没变，选色流程图可以保留。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-skills">按任务选择技能</a></div>

<!--
授课提示：区分读者要运行服务还是调用函数。
-->

---

## 从一份源稿到多种成品

`writing` 统筹跨文件检查，`writing-markdown` 处理源稿结构。

网页导航交给 `writing-vuepress`，印刷排版交给 `writing-latex`，课堂放映交给 `writing-presentation`。

同一张图在三种成品中可以采用不同的大小。

**把附录中的柱状图换成新版，试着沿三个入口复查。**

1. 在网页上从目录进入附录，检查新图和图注是否对应。
2. 在PDF里按实际大小读刻度，检查图和图注是否分离。
3. 在课堂上先展示问题，翻页后再显示计算结果。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-skills">按任务选择技能</a></div>

<!--
授课提示：请同学解释为什么课件不宜直接缩印整页教材。
-->

---

## 同一张图，怎样选Marp模板？

| 模板 | 第一页怎么问 | 下一页拿什么验证 |
| --- | --- | --- |
| 理论课 | 等于平均值时会换色吗？ | 用20、30、40分钟逐个代入条件 |
| 实践案例课 | 换数据后怎样重画？ | 运行程序，比较新图与预测 |
| 附录课 | 数字写错了，为什么没报错？ | 对照三份记录的检查结果 |

**模板决定讲解的起点，页数由学生要完成的任务决定。**

<div class="callout">学生想学会自己出图。只演示一遍平均值的计算过程，还缺哪一步？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-marp">课件编排</a></div>

<!--
授课提示：请三组同学各选一个问题，说出下一页准备展示的证据。
-->

---

## 用DSH安排一次读图练习

> 用附录模板做两页。先看图找出写错的数字，翻页再看三份记录的检查结果。

<div class="split"><figure><img src="../appendix/img4/study-minutes-mean.png" alt="五天学习时长，虚线表示平均值" style="max-height:315px"><figcaption>第一页应让学生自己读图</figcaption></figure><div><strong>试讲时先停在第一页</strong><ol><li>请一位同学读出第五根柱子的高度。</li><li>再请另一位同学读虚线的高度。</li><li>翻到第二页，找出哪份稿件虽然零报错，数字却仍然写错。</li></ol></div></div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-marp">课件编排</a></div>

<!--
授课提示：返回开头的学习时长图，先请学生指出第五根柱子的高度，再请另一位学生读平均线。
-->

---

## 用ChatGPT设计一道能区分两种写法的题

> 用理论模板讲大于和大于等于。先猜三根柱子的颜色，翻页再验证。

三天的平均值是30分钟。保持数据不变，只换判断条件。

| 判断条件 | 20分钟 | 30分钟 | 40分钟 |
| --- | --- | --- | --- |
| 大于平均值 | 灰蓝 | **灰蓝** | 深绿 |
| 大于或等于平均值 | 灰蓝 | **深绿** | 深绿 |

<div class="callout">原来五天中，没有一天恰好是36分钟。用原图能区分这两种写法吗？</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-marp">课件编排</a></div>

<!--
授课提示：只有中间一根改变。让学生解释为什么原来五天的数据无法区分这两种写法。
-->

---

## 源稿改好了，放映页也更新了吗？

重新生成放映页，再用 `ascend310b_writing_deck_render` 检查图片和裁切。

- 提问页有没有提前显示答案？
- 教材链接能否打开对应小节？
- 讲师备注是否只在讲师视图中出现？

**现场试一次**　把提问页里的“平均值是多少”改成“哪两天超过平均值”，重新生成并放映。

<div class="callout">如果屏幕上仍是旧问题，先核对放映文件的位置和生成时间，再查构建记录。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-marp">课件编排</a></div>

<!--
授课提示：先核对放映页内容，再让后排同学读图。页面没有越界也可能看不清小字。
-->

---

## 图放错了，为什么两端都是零错误？

原文要求读者比较第五根柱子和平均线。下面两张图都能打开，哪一张能回答问题？

<div class="split"><figure><img src="../appendix/img4/study-minutes-mean.png" alt="五根柱子与平均线" style="max-height:302px"><figcaption>甲　按天记录的学习时长</figcaption></figure><figure><img src="../appendix/img5/mean-colors.png" alt="根据平均值判断颜色的流程" style="max-height:302px"><figcaption>乙　程序选择颜色的过程</figcaption></figure></div>

只读到文件名时，请标出需要看图核实的位置。能打开图片时，请指出柱顶和虚线。

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-improve">改进写作插件</a></div>

<!--
授课提示：让学生区分文件存在与图意一致。
-->

---

## 四份记录，两端能发现哪一种错误？

保持正文和图注不变，只改图片引用。两端实测结果按 **错误数／警告数** 列出。

| 图片引用 | DSH | ChatGPT | 打开文稿后怎样判断 |
| --- | :---: | :---: | --- |
| 正确的柱状图 | 0／0 | 0／0 | 能找到第五根柱子和平均线 |
| 文件不存在 | **1／0** | **1／0** | 找到失效路径，核对文件名 |
| 换成了选色流程图 | 0／0 | 0／0 | **漏掉了错图**，图中没有柱子 |
| 原图改名，引用同步更新 | 0／0 | 0／0 | 图意没变，改名不应触发误报 |

<div class="callout"><strong>怎样检验新规则？</strong> 让助手打开图片，指出第五根柱子和平均线。<br>第三份应提示图文不符。第四份只是改了文件名，不应误报。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-improve">改进写作插件</a></div>

<!--
授课提示：用相同的正确稿生成四个副本，保持换行符一致。两端现有的记录检查都只报出缺图。让学生说明如何用第三份检查漏报、用第四份检查误报。
-->

---

## 换成昇腾310B实验，怎样判断结论写过头了？

> 模型转换成功，已经在开发板上完成推理。请帮我看一下，这句话有足够的依据吗？

| 手里的材料 | 可以写到哪一步 | 还需要什么 |
| --- | --- | --- |
| 转换日志和生成的OM文件 | 模型转换完成 | 实际加载与执行记录 |
| 同一次请求的输入、NPU执行记录和输出 | 这次推理完成 | 带标注的测试数据和评价方法 |
| 一张结果截图 | 页面显示了结果 | 证明结果来自哪一次执行的记录 |

<div class="callout">请助手逐句指出依据。只有转换日志时，试着把开头那句话改成有证据支持的表述。</div>

<div class="source">教材：<a href="https://310b.cn/appendix/appendix5.html#src-appendix-appendix5-improve">改进写作插件</a></div>

<!--
授课提示：让学生指出缺少哪次运行的输入、输出和日志。
-->
