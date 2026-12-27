---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "第10章：AI项目工程化与交付"
---

<!-- _class: cover -->

# 第10章：AI项目工程化与交付

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从 250 个检测结果到一次区域告警

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h1">教材 §10.1</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先请学生说出一个人停留十秒时希望收到几条通知。提醒大家，后面的回放有标准答案，现场检测仍需单独验证。
-->

---

<!-- _class: center -->

## 十秒钟，应该写入多少条记录？

一个人走进设备区，停留 10 秒后离开。
摄像头每秒采集 25 帧，每一帧都正确检出了人。

> 第 5 秒又走进一个人。数据库要多一条记录吗？

今天要交付三个结果：能解释的规则、能重现的测试、能恢复的版本。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h1">教材 §10.1</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先收集按帧、按人、按区域三种回答。请学生指出每种计数需要保存哪些历史信息。
-->

---

<!-- _class: section -->

# 01

## 需求、指标与评测

从一个动作写出一条能核对的要求

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h2">教材 §10.2</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先约定区域被占用算一次事件，再讨论触发条件。
-->

---

<!-- _class: center -->

## 一次占用可以包含多个人

| 现场动作 | 当前人数 | 新增记录 |
|---|---:|---:|
| 第一人持续停留，达到确认条件 | 1 | 1 |
| 第二人随后进入 | 2 | 0 |
| 第一人离开，第二人仍在 | 1 | 0 |
| 两人都离开 | 0 | 0 |

本例按区域占用计次。逐人登记还需要目标关联。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h2">教材 §10.2</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
请学生用自己的话描述事件的单位。强调两人交换位置可能仍属于同一次占用。
-->

---

<!-- _class: center -->

## 三个时间参数分别防什么错误？

| 参数 | 课堂配置 | 要限制的风险 |
|---|---:|---|
| 确认时间 | 600 ms | 短暂经过引起提醒 |
| 冷却时间 | 1000 ms | 短时遮挡引起重复提醒 |
| 最大观测间隔 | 400 ms | 把缺失画面误当成持续停留 |

> 只在 0 ms 和 600 ms 看见人，能确认持续进入吗？

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h2">教材 §10.2</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
不能。间隔超过了四百毫秒。加上一帧三百毫秒的有效有人观测后再判断。
-->

---

<!-- _class: center -->

## 80 ms 和 600 ms 从哪里开始计时？

- 单帧耗时从读帧成功算到预览编码完成。
- 规则确认用时从首次有效进入算到首次满足持续条件。
- 用户等待还包括发布、网络传输、页面轮询和绘制。

即使单帧耗时低于 80 ms，规则仍需观察至少 600 ms。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h2">教材 §10.2</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
两个数字分别是示例性能目标和规则设置。请学生标出摄像头缓存在哪段计时之前。
-->

---

<!-- _class: section -->

# 02

## 实时流水线与事件判断

跟一帧图像走到数据库

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h3">教材 §10.3</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
让学生沿图找出图像所有者、模型所有者和历史记录的保存位置。
-->

---

<!-- _class: visual -->

## 浏览器关闭后，谁继续检测？

![采集线程与主线程通过一个待处理位置相连](../book/img10/architecture.png)

主线程驱动检测。网页读取快照，数据库单独保存事件。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h3">教材 §10.3</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
从摄像头开始读图，再反向从 HTTP 接口找到两类数据来源。询问第二个浏览器是否会再打开一次相机。
-->

---

<!-- _class: center -->

## 交接工程时，哪些目录必须一起保留？

| 目录 | 负责什么 |
|---|---|
| `samples/chapter10` | 应用、规则、合成输入、测试与报告 |
| `samples/case2` | SSD300 后端、解码器与分档模型清单 |
| `samples/common` | 识别档位、下载文件、校验摘要 |

先读 `configs/default.json`，找出区域、分数、时间三类条件。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h4">教材 §10.4</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
让学生指出仅复制第十章目录会丢失哪些依赖。配置副本可以交给回放程序和实机程序共用。
-->

---

<!-- _class: center -->

## 模型输出怎样变成原图上的人框？

1. BGR 图像直接缩放为 300 × 300，转 RGB、归一化并排列通道。
2. NPU 执行 OM，解码器按 8732 个先验框还原候选框。
3. 筛选人员类别，执行非极大值抑制，再映射回原图。

1280 × 720 的原图中，模型平面上的点 (150, 225) 对应 (640, 540)。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h5">教材 §10.5</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
请分别计算两个方向的缩放比例。若换成补边缩放，逆变换还需要扣除实际填充量。
-->

---

<!-- _class: center -->

## 帧率稳定，画面为什么越来越旧？

假设每秒采集 25 帧，主线程每帧耗时 50 ms。

| 推演量 | 算式 | 结果 |
|---|---|---:|
| 每秒处理能力 | 1000 ÷ 50 | 20 帧 |
| 十秒后的积压 | (25 − 20) × 10 | 50 帧 |
| 队尾的等待时间 | 50 × 50 ms | 2.5 秒 |

先入先出会把来不及处理的画面留给未来。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h6">教材 §10.6</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
这里忽略启动和调度开销，只做数量级估计。让学生解释加长队列为什么无法提高处理能力。
-->

---

<!-- _class: center -->

## 只保留最新帧，哪一帧会消失？

| 时刻 | 采集与处理 | 等待位置 |
|---|---|---|
| 0 ms | 取走 A，开始处理 | 空 |
| 40 ms | 收到 B | B |
| 70 ms | 取走 B | 空 |
| 80 ms | 收到 C | C |
| 120 ms | 收到 D | D |
| 140 ms | 取走 D | 空 |

若目标只在 C 帧出现，后面的规则还能发现它吗？

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h6">教材 §10.6</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
把单帧位置画在黑板上，让学生自己擦掉 C 写上 D。说明覆盖只影响未取走的帧。
-->

---

<!-- _class: visual -->

## 140 ms 时为什么取走 D？

![140 ms 时为什么取走 D？](../book/img10/timing.png)

C 到达后还没有人取走它，D 先到了。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h6">教材 §10.6</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
沿主线程行标出 B 的处理区间。请学生说明 C 被覆盖时 B 为什么仍可继续处理。
-->

---

<!-- _class: center -->

## 分数最高的人框一定计入人数吗？

合成图像为 100 × 100，横向范围为左闭右开的 [25, 75)，纵向为 [20, 90)。

| 框 | 像素坐标 | 分数 | 底边中点 |
|---|---|---:|---|
| A | (20, 10, 40, 70) | 0.83 | (30, 70) |
| B | (50, 15, 70, 80) | 0.71 | (60, 80) |
| C | (65, 10, 85, 70) | 0.95 | (75, 70) |

C 恰好落在右边界，区内只有 A 和 B。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先遮住最后一行答案，计算 C 框的横坐标。说明底边中点近似脚部位置的适用条件。
-->

---

<!-- _class: visual -->

## 用底边中点判断，C 在哪一侧？

![用底边中点判断，C 在哪一侧？](../book/img10/roi.png)

右边界不计入，即使 C 的置信度最高也排除。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
图中的三个圆点来自合成数据，试把右边界扩大到八十。
-->

---

<!-- _class: visual -->

## 哪条转换会写入新事件？

![四种告警状态与触发条件](../book/img10/alarm.png)

只有等待确认达到时长时写入。观测间隔超过 400 ms 时先复位。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
用手指沿着已告警到冷却再返回的路径走一次。冷却中返回不会经过新事件的写入边。
-->

---

<!-- _class: center -->

## 先手算第一次确认

| 时间（ms） | 区内人数 | 状态 |
|---:|---:|---|
| 200 | 1 | 开始等待 |
| 400 | 0 | 取消等待 |
| 600 | 1 | 重新开始 |
| 800 | 2 | 等待 |
| 1000 | 1 | 等待 |
| 1200 | 2 | 确认，写入一条记录 |

等待从 600 ms 开始。人数变化不打断连续占用。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
请学生指出为什么记录人数为二而新增事件只有一条。时间使用采集时钟。
-->

---

<!-- _class: center -->

## 冷却到期的那一帧属于谁？

- 1400 ms 无人，1600 ms 返回，合并到原事件。
- 1800 ms 再次无人，随后 2200 和 2600 ms 仍然无人。
- 2800 ms 恰好达到冷却期限，当前帧有人，重新计时。
- 3100 和 3400 ms 继续有人，第二条事件在 3400 ms 确认。

> 如果删除 3100 ms 这一帧，会发生什么？

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
相邻间隔变成六百毫秒。程序先重置，再以三千四百毫秒为新起点。
-->

---

<!-- _class: visual -->

## 两个时刻都显示已告警，记录数相同吗？

![两个时刻都显示已告警，记录数相同吗？](../book/img10/timeline.png)

1200 ms 写入，1600 ms 恢复原事件。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
请学生识别短暂返回和新事件，沿时间轴指出何时才需要写入第二行。
-->

---

<!-- _class: center -->

## 检查状态，还是检查一次转换？

```python
if self.state == "cooling":
    self.state = "active"
elif self.state == "pending" and t - self.since >= self.cfg["hold_ms"]:
    self.state = "active"
    return {"start_ms": self.since, "confirmed_ms": t, "count": count}
```

两条路径都到达 active。只有第二条路径返回新事件。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h7">教材 §10.7</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
仅摘取有人分支。先处理观测间隔和冷却到期，再进入这两种情况。
-->

---

<!-- _class: center -->

## 网页能打开，摄像头就正常吗？

| 请求 | 需要核对的信号 |
|---|---|
| `/` | 页面可以加载 |
| `/api/health` | 就绪、实际尺寸、处理数持续增长 |
| `/preview.jpg` | 最新图像能显示且与现场相符 |
| `/api/events` | 演示后出现了新的事件编号 |

首帧前或快照过期时，健康接口和预览返回 503。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h8">教材 §10.8</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
让学生区分服务仍在但未就绪与服务进程已经退出。历史事件也可能来自上一次启动。
-->

---

<!-- _class: visual -->

## 从页面核对人数、状态和记录

![从页面核对人数、状态和记录](../book/img10/monitor-demo.png)

合成数据演示。两个有效框对应同一次占用。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h8">教材 §10.8</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
页面示意采用合成检测框和示例事件，不能作为板端实景截图。
-->

---

<!-- _class: section -->

# 03

## 交付、验收与回归

让候选版本失败一次，再证明已经恢复

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
现在只用普通计算机验证规则，把实机项目另列为待测任务。
-->

---

<!-- _class: visual -->

## 先定位失败发生在哪条路径

![合成回放与实机检测共用告警规则](../book/img10/tests.png)

回放能验证规则。真实检测效果还需要有标注的现场输入。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
接口测试使用内存数据库和模拟后端。请学生说出这一测试能支持的结论和不能支持的结论。
-->

---

<!-- _class: center -->

## 在普通计算机上复现两条告警

进入 `samples/chapter10/`，使用 Python 标准库运行。

```bash
python -m unittest discover -s tests -v
python replay.py --output outputs/base.json
```

检查带 ALARM 的两行。确认时刻为 1200 ms 和 3400 ms，确认人数依次为 2 和 1。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先确认输出路径没有同名文件。让学生在报告中定位输入摘要、逐帧状态和预期时刻。
-->

---

<!-- _class: center -->

## 把确认时间提高到 800 ms

```bash
python replay.py --hold-ms 800 --baseline outputs/base.json --output outputs/long.json
```

| 条件 | 第一次停留 | 第二次停留 |
|---|---|---|
| 600 ms | 1200 ms 确认 | 3400 ms 确认 |
| 800 ms | 1400 ms 已无人 | 片段结束前未达标 |

退出码 1 表示原验收条件没有通过。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
重点提问一千四百毫秒时已经过去八百毫秒，为什么不能告警。此时观测为无人。
-->

---

<!-- _class: center -->

## 两次告警都对，为什么测试仍要失败？

| 只改一项 | 首次分歧 | 确认时刻 |
|---|---|---|
| 右边界扩大到 0.80 | 0 ms，人数由 0 变为 1 | 不变 |
| 冷却缩短到 200 ms | 1600 ms，进入等待状态 | 不变 |

在报告中找到 `first_change`，核对时刻、字段、预期与实际值。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
回归检查同时比较状态、人数和事件内容。模型变化和固定规则变化要采用不同的验证标准。
-->

---

<!-- _class: center -->

## 11 条告警中有几条有效？

假设一小时内有 10 次应报事件。11 条告警中，8 条首次匹配，2 条重复，1 条发生在无人时段。

- 事件召回率为 8 ÷ 10，即 80%。
- 若重复也计为无效，事件精确率为 8 ÷ 11，约 72.7%。
- 无人误报每小时 1 次，多余提醒每小时 3 次。

同一份记录中，误报的定义会改变验收结论。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
这一页是手算题。先要求学生给出一对一匹配规则，再计算各项指标。
-->

---

<!-- _class: visual -->

## 单帧 70 ms，为什么每 35 ms 完成一帧？

![单帧 70 ms，为什么每 35 ms 完成一帧？](../book/img10/stages.png)

沿同一种颜色看延迟。沿输出行看吞吐量。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
这是理想化的独立资源假设，不是当前板端的处理时序。
-->

---

<!-- _class: center -->

## 三个完成时刻只跨过两个间隔

结果分别在 0、40、80 ms 完成。

> 处理帧率 = 1000 × (3 − 1) ÷ 80 = 25 FPS

窗口按最新 300 个样本计算。若只有 20 个样本，p95 取升序的第 19 项。此时最大的一次卡顿可能完全没有反映在 p95 中。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
强调处理间隔和单帧耗时是两个量。请学生构造十九个三十毫秒加一个九百毫秒的反例。
-->

---

<!-- _class: center -->

## 怎样安排一次板端采样？

在目标开发板上准备匹配的 OM 与摄像头后执行。

```bash
python app.py --frames 350 --report docs/evidence/run01/frames.jsonl
python benchmark.py docs/evidence/run01/frames.jsonl --warmup 50
```

每轮保留 300 帧，扣除预热计数。不同档位分别记录，重复时更换目录。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
这是一份实验方案。分别读出排队、读帧到编码和读帧到发布的分位数，不能直接把各阶段分位数相加。
-->

---

<!-- _class: center -->

## 8T 实测：采集的帧都处理了吗？

Ascend310B4 · CANN 8.0.0 · SSD300 ResNet-50 · C922，640×480 MJPG

| 轮次 | 采集 | 覆盖 | 处理 FPS | 后端 p95 | 读帧至编码 p95 |
|---|---:|---:|---:|---:|---:|
| 1 | 556 | 256 | 8.09 | 100.51 ms | 144.02 ms |
| 2 | 553 | 253 | 8.13 | 100.23 ms | 143.02 ms |
| 3 | 551 | 251 | 8.16 | 99.86 ms | 142.74 ms |

每轮预热 50 帧，再处理 300 帧。第一轮约 46% 的采集帧被覆盖。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/blob/main/samples/chapter10/docs/02-8t-validation.md">8T 验证记录</a></div>

<!--
请学生核对采集数减去覆盖数。后端耗时包含传输，不能解释为算子耗时。这是离线开发验证，第一轮读取了监控接口。相机现场没有新事件，不能据此计算召回率。没有达到此前举例的每秒二十五帧和八十毫秒目标。
-->

---

<!-- _class: center -->

## 第七帧为什么恰好确认告警？

另取一段 10 FPS 的行人视频，按视频时间逐帧执行 8T NPU 推理。

| 帧序号 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 时间（ms） | 0 | 100 | 200 | 300 | 400 | 500 | 600 |
| 区内人数 | 2 | 2 | 1 | 2 | 2 | 2 | 1 |

前 150 帧只生成一条事件。人数变化没有中断占用。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h9">教材 §10.9</a> · <a href="https://github.com/zhouxzh/Ascend310B/blob/main/samples/chapter10/docs/02-8t-validation.md">8T 视频验证</a></div>

<!--
第一帧时间为零，七帧之间有六个间隔。视频时间与推理所花的实际时间分开看。本次使用案例 2 的 vtest.avi，不能据此声称真实摄像头已经触发告警或系统具备实时十帧的能力。
-->

---

<!-- _class: center -->

## 先测相机，再测模型

C922 报告设置为 30 FPS。独立读取 101 个时间戳，计算 100 个间隔。

| 原始设置 | 临时关闭自动降帧 | 恢复设置 |
|---:|---:|---:|
| 22.00 FPS | 30.01 FPS | 23.99 FPS |

`python scripts/measure_capture.py` 运行前需让出摄像头。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
先前约十五帧来自处理窗口估算。本次独立对照不能排除光照和负载的影响。
-->

---

<!-- _class: center -->

## 能不能在 softmax 之前排除一些框？

当人员分数低于背景分数时，即使只考虑这两项，人员概率也不到一半。

```python
keep = scores[0, 1] >= scores[0, 0]
```

- 只对单一人员任务、阈值高于 0.5 且排布匹配时启用。
- 对保留项同步选择先验框和偏移量，仍用所有类别计算概率。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
比较同一份 ResNet-18 OM。要求逐帧人数和事件一致，并通过浮点数值测试。
-->

---

<!-- _class: visual -->

## 同样接近 30 FPS，应该选哪一个？

![同样接近 30 FPS，应该选哪一个？](../book/img10/comparison.png)

两款 MobileNet 漏掉两段占用。预筛版 ResNet-18 命中两段。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
同一块八算力板的第二组实验。速度来自摄像头，业务事件来自拼接片段，两项观察不等于现场准确率。
-->

---

<!-- _class: center -->

## 保留同一份 OM，单独比较解码

| ResNet-18 | 处理帧率 | 解码 p95 | 读帧至编码 p95 |
|---|---:|---:|---:|
| 完整解码 | 22.01～22.25 | 14.80～15.13 ms | 66.32～66.96 ms |
| 人员预筛 | 29.98～30.01 | 1.59～1.65 ms | 32.97～38.81 ms |

固定视频前 150 帧，两个版本的区内人数逐帧相同。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h10">教材 §10.10</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
每组独立三轮，预热五十帧后统计三百帧。请区分解码优化和模型更换各自带来的收益。
-->

---

<!-- _class: center -->

## 摄像头断开时，怎样避免显示旧画面？

| 观察结果 | 排查方向 |
|---|---|
| 页面能打开，健康接口返回 503 | 首帧未到或快照已过期 |
| 浏览器连接失败 | 进程已退出或转发中断 |
| 历史可读，处理计数停住 | 检查采集和主循环 |
| 重新启动后仍有旧记录 | 按新增编号复核恢复结果 |

界面在请求失败时隐藏旧预览。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h11">教材 §10.11</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
程序不会自动重连。重启时仍在区域内的人员可能再次触发，需要说明持久化历史与内存状态的区别。
-->

---

<!-- _class: center -->

## 同名 OM 能直接互换吗？

```bash
python release.py --tier 8T --create outputs/inventory-8T.json
python release.py --tier 20T --check outputs/inventory-8T.json
```

第二行故意选择不同档位，预期被拒绝。

离线练习只比较代码和模型元数据。核对模型实物还要加 `--require-model`。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h12">教材 §10.12</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
补充记录代码提交、运行环境、实际模型修订和配置。摘要一致需要有可信的参考清单。
-->

---

<!-- _class: visual -->

## 切换前先保留恢复路径

![核对候选版本，验收失败就恢复旧版本后复测](../book/img10/delivery.png)

恢复后检查新帧和新事件，才能确定应用重新可用。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h13">教材 §10.13</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
说明本次演练只恢复规则。真实版本切换还要检查模型、配置、数据库兼容性和资源释放。
-->

---

<!-- _class: center -->

## 回退后用相同输入复测

```bash
python replay.py --baseline outputs/base.json --output outputs/restored.json
```

1. 输入摘要与基线相同。
2. 配置差异为空，确认时刻恢复为 1200 和 3400 ms。
3. 保留失败报告，解释 800 ms 版本漏报的原因。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h13">教材 §10.13</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
恢复练习不需要改写原配置。请学生说明为什么不能把这次回放称为整机回滚成功。
-->

---

<!-- _class: center -->

## 恢复后先查旧记录，再查新编号

| 8T 固定视频演练 | 基线 | 候选 | 恢复基线 |
|---|---|---|---|
| 故障候选 | 编号 1 | 无新增 | 编号 2 |
| 优化候选 | 编号 3 | 编号 4 | 编号 5 |

首次恢复步骤用时约 4.71 秒，截止到 HTTP 复核通过。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h13">教材 §10.13</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
三个快照使用独立的演练数据库，共享旧记录。演练期间仅停止本次创建的进程，计时没有包含最初发现问题和停止候选的时间。
-->

---

<!-- _class: center -->

## 告警少了一半，先查什么？

第一天运行 8 小时，收到 16 条。第二天运行 4 小时，收到 8 条。

- 对齐观测时段，再看中断和覆盖记录。
- 用固定样本查软件回归，用新画面查光照和机位变化。
- 复核人工标注事件，确认是否真的出现漏报。

两个平均数都是每小时 2 条，仍需核实缺失的四小时。

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h14">教材 §10.14</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
让学生解释为什么每天运行完全相同的图片看不到新安装的遮阳帘。
-->

---

<!-- _class: center -->

## 课堂交接任务

把分数阈值从 0.55 提高到 0.80，其他条件保持不变。

1. 预测第一次人数变化、第一次确认人数和最终告警数。
2. 交换配置与报告，让另一组定位最早出现分歧的帧。
3. 恢复默认配置，用原始输入证明行为已恢复。

进阶任务：两只背包先后放在同一位置，怎样避免把停留时间相加？

<div class="source"><a href="../book/chapter10.html#src-book-chapter10-h15">教材 §10.15</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/chapter10">配套工程 samples/chapter10</a></div>

<!--
八百毫秒首次人数不同。第一次告警仍在一千二百毫秒出现但人数为一，第二次消失。背包练习需要目标关联与独立状态。
-->
