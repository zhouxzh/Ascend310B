---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "附录 3：Python 基础"
---

<!-- _class: cover -->

# 附录 3：Python 基础

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## 从语法基础到可运行的数据处理脚本



<!--
从模型清单出发，最后写出一个可以检查的统计函数。
-->

---

<!-- header: "附录 3：Python 基础　›　**学习目标**" -->

<!-- _class: center -->

## 本讲目标与路线

- 掌握数据类型与容器
- 用控制流和函数组织脚本
- 读写JSON与命令行参数
- 用调试和验证保证可复现

> 本讲步骤：处理数据 → 编写控制流 → 组织函数 → 读写文件 → 调试验证


<!--
让学生先猜一行 JSON 文本读入后是什么类型。
-->

---

<!-- header: "附录 3：Python 基础　›　**数据类型与容器**" -->

<!-- _class: section -->

# 01

## 数据与代码组织
---

<!-- _class: center -->

## 数字10和文本 "10" 相加会发生什么？

```python
value = "10"
print(value + "2")
print(int(value) + 2)
```

第一行输出 `102`，第二行输出 `12`。

> 如果文件里读到的是空字符串，怎样在转换之前发现它？


<!--
要求学生先说出类型。可以用 repr 查看空格和空字符串，再决定缺失值策略。
-->

---

<!-- _class: center -->

## 用元组表示形状，用列表收集结果

```python
shape = (1, 3, 224, 224)
results = []
results.append("cat")
results.append("dog")
print(shape[-1], len(results), results[0])
```

预测输出，再把 `results[0]` 改为 `results[-1]`。


<!--
先输出 224、2 和 cat。负索引从末尾计数，修改后最后一项为 dog。
-->

---

<!-- _class: center -->

## 用字典描述一个模型

```python
model = {"model_id": "demo", "precision_mode": "fp16"}
print(model["model_id"])
print(model.get("status", "待检查"))
```

必填字段直接按键读取，可选字段用 `get` 指定默认值。这里没有 `status` 键，所以输出“待检查”。如果键存在但值为 `None`，输出会怎样变化？


<!--
区分键不存在和键存在但值为空。默认值不能当作实测状态。
-->

---

## 怎样找出同一批记录里重复的模型编号？

```python
ids = ["a", "b", "a", "c"]
seen = set()
for i, name in enumerate(ids):
    if name in seen:
        print(i, name)
    seen.add(name)
```

第二次遇到a时输出 `2 a`。集合适合判断一个编号是否出现过，列表保留输入顺序。

> 只保留set(ids)，还能找出重复项原本位于哪一行吗？

<!-- 比较集合去重和逐项检查。下标从零开始，给用户显示行号时注意偏移。 -->

---

<!-- header: "附录 3：Python 基础　›　**遍历与统计**" -->

<!-- _class: center -->

## 遍历清单，只选择FP16条目

```python
models = [{"precision_mode": "fp16"},
          {"precision_mode": "fp32"},
          {"precision_mode": "fp16"}]
for i, model in enumerate(models):
    if model["precision_mode"] == "fp16":
        print(i)
```

输出下标为0和2。若只想找第一项，应在哪里加 `break`？


<!--
在条件内打印后退出循环。下一页继续用这份清单。
-->

---

<!-- _class: center -->

## 按精度统计模型数量

```python
def count_by_precision(models):
    result = {}
    for model in models:
        mode = model["precision_mode"]
        result[mode] = result.get(mode, 0) + 1
    return result
```

把上一页的列表传给函数。为什么第二次读到fp16时计数会变成2？


<!--
第一次 get 使用默认值零，第二次返回已有的 1。让学生手写每轮循环后的字典。
-->

---

## 默认值在哪些情况下会生效？

```python
def label(name, precision="fp16"):
    return f"{name}: {precision}"

print(label("net_a"))
print(label("net_b", precision="fp32"))
print(label("net_c", None))
```

省略第二个参数时使用fp16。显式传入None时，函数会收到None。

> 如果不允许空精度，应在函数的哪里检查？

<!-- 在拼接字符串前验证类型和允许的取值。比较省略参数、空字符串与 None 三种输入。 -->
---

<!-- header: "附录 3：Python 基础　›　**文件与 JSON**" -->

<!-- _class: section -->

# 02

## 文件、JSON与验证
---

<!-- _class: center -->

## 用dataclass给每条记录固定字段

```python
from dataclasses import dataclass

@dataclass
class ModelRecord:
    model_id: str
    embedding_dim: int

record = ModelRecord("demo", 512)
print(record.embedding_dim)
```

再建一条维度为256的记录，两条记录分别保存自己的属性。


<!--
对照字典的键访问与对象的属性访问。说明实例方法中的 self 指向当前对象。
-->

---

<!-- _class: center -->

## 读取文件时，哪个步骤可能失败？

```python
import json
from pathlib import Path

path = Path("models.json")
text = path.read_text(encoding="utf-8")
models = json.loads(text)
print(count_by_precision(models))
```

假设文件保存了前面的模型列表，函数已定义。先预测文件不存在时程序会停在哪一行。


<!--
依次讨论 FileNotFoundError、JSONDecodeError 和缺少 precision_mode 引起的 KeyError。
-->

---

<!-- _class: center -->

## JSON文本怎样变回列表？

模型列表中的每个元素都用一条字典表示。

```python
import json
rows = [{"precision_mode": "fp16"}]
text = json.dumps(rows, ensure_ascii=False)
restored = json.loads(text)
print(type(text), type(restored))
assert restored == rows
```

若把text直接交给统计函数，循环会依次取出什么？


<!--
字符串循环逐个取字符。让学生用 type 确认类型，再用断言比较内容。
-->

---

<!-- header: "附录 3：Python 基础　›　**命令行、异常与异步**" -->

## 把模型编号变成命令行参数

```python
import argparse

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-id", required=True)
    args = parser.parse_args()
    print(args.model_id)
```

选项名为 `--model-id`，解析后使用属性 `args.model_id` 读取。

<!-- 让学生先找出哪一行规定参数不能为空，再预测省略它时会发生什么。 -->

---

## 为什么要单独判断程序入口？

在pick.py的main函数定义之后添加以下两行。

```python
if __name__ == "__main__":
    main()
```

| 运行方式 | 发生什么？ |
|---|---|
| `python pick.py --model-id demo` | 执行main，打印demo |
| `python pick.py` | 提示缺少必需参数 |
| `import pick` | 定义函数，等待调用 |

<!-- 保存为 pick.py。再省略必需参数，观察帮助信息和退出状态。导入模块时不会自动执行 main。 -->

---

## 坏文件和坏数据，怎样分别提示？

```python
import json
from pathlib import Path

try:
    text = Path("models.json").read_text(encoding="utf-8")
    rows = json.loads(text)
except FileNotFoundError:
    print("找不到清单")
except json.JSONDecodeError as err:
    print("格式错误，行号", err.lineno)
```

解析成功后，还要检查顶层类型和每个条目的必需字段。

<!-- 分别准备不存在的文件、少一个右括号的文本和合法的空列表，比较三种结果。 -->

---

## 调用另一个程序，怎样知道它是否成功？

```python
import subprocess
import sys

result = subprocess.run(
    [sys.executable, "--version"],
    capture_output=True, text=True)
print(result.returncode)
print(result.stdout, result.stderr)
```

程序返回后，先读退出码，再分别查看标准输出和错误输出。使用当前解释器可避免误用另一套Python。

<!-- 让学生把版本参数改成一个不存在的选项，观察非零退出码。 -->

---

## 两个任务都在等待时，怎样让它们交替推进？

```python
import asyncio

async def read_status(name):
    await asyncio.sleep(1)
    return name

async def main():
    jobs = [read_status("A"), read_status("B")]
    print(await asyncio.gather(*jobs))

asyncio.run(main())
```

两次等待可以重叠。把等待换成长时间的同步计算会怎样？

<!-- sleep 模拟等待，gather 按输入顺序返回结果。同步计算会阻塞事件循环。 -->

---

<!-- header: "附录 3：Python 基础　›　**函数测试与练习**" -->

<!-- _class: center -->

## 用三个输入检查统计函数

```python
assert count_by_precision([]) == {}
row = {"precision_mode": "fp16"}
assert count_by_precision([row, row]) == {"fp16": 2}
print(count_by_precision([{}]))
```

最后一行有意省略必填字段。读异常类型和出错行，定位缺少的键。


<!--
前两条断言应通过。第三个调用抛出 KeyError，请学生决定缺字段时是拒绝条目还是单独计数。
-->

---

<!-- header: "附录 3：Python 基础　›　**输入检查与单元测试**" -->

## 统计前先验证每条记录

```python
def validate(rows):
    if not isinstance(rows, list):
        raise TypeError("需要列表")
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TypeError(f"第 {i} 项需要字典")
        mode = row.get("precision_mode")
        if not isinstance(mode, str) or not mode.strip():
            raise ValueError(f"第 {i} 项精度无效")
```

<!-- 把不同错误放入第二项，检查提示是否准确指出下标。空列表是允许的。 -->

---

<!-- _class: center -->

## 练习：给模型清单增加输入检查

<div class="split lesson"><div><h3>先约定规则</h3><p>每条记录都需要精度字段。</p><p>空列表返回空字典，缺少字段时指出出错下标。</p></div><div><h3>再验证程序</h3><p>测试空列表、两条同精度记录和一条缺字段记录。</p><p>从JSON文本恢复后再测一次。</p></div></div>

> 如果有人把数字写成字符串，应该在哪一步检查类型？


<!--
在读取和解析成功后、业务计算之前检查字段。练习把解析与统计分成两个函数。
-->
