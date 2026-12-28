import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { presentationCatalog } from "../src/presentation/catalog.mjs";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(scriptDir, "..");
const sourceDir = path.join(repoRoot, "src", "presentation");
const write = process.argv.includes("--write");
const force = process.argv.includes("--force");

function scaffold(entry) {
  const plan = entry.lessonPlan
    .map((item, index) => `${index + 1}. ${item}`)
    .join("\n");
  return `---
marp: true
theme: ascend310
paginate: true
size: 16:9
header: "${entry.title}"
---

<!-- presentation-scaffold: ${entry.id} -->

<!-- _class: cover -->

# ${entry.title}

<div class="byline">周贤中 · zhouxzh@gdut.edu.cn</div>

## ${entry.lessonPlan[0]}

<!--
用具体场景说明学生学完后能解决的问题。
-->

---

<!-- header: "${entry.title}　›　**学习目标**" -->

## 本讲要解决的问题

${plan}

<!--
用一个贯穿全课的例子连接这些问题。
-->

---

<!-- header: "${entry.title}　›　**应用与验证**" -->

## 课堂练习

${entry.lessonPlan.at(-1)}

<!--
补充任务条件、学生需要完成的操作与判断依据。按教学需要在练习前增加原理、图解和操作页。
-->
`;
}

let created = 0;
let skipped = 0;
for (const entry of presentationCatalog) {
  if (entry.status !== "scaffold" || !entry.build) continue;
  const target = path.join(sourceDir, entry.source);
  if (fs.existsSync(target) && !force) {
    skipped += 1;
    continue;
  }
  console.log(`${write ? "写入" : "预览"} ${path.relative(repoRoot, target)}`);
  if (write) {
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, scaffold(entry), "utf8");
  }
  created += 1;
}

console.log(
  `${write ? "已生成" : "将生成"} ${created} 份课件框架，跳过 ${skipped} 份已有文件。`,
);
if (!write) {
  console.log("这是预览；确认后运行 node scripts/scaffold-presentations.mjs --write");
}
