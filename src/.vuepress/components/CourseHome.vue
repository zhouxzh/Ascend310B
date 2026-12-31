<script setup>
import { ref } from "vue";

const routes = [
  {
    label: "第一次使用开发板",
    steps: [
      ["配置开发板环境", "检查系统、驱动和软件环境，为首次推理做好准备。", "/appendix/appendix1.html"],
      ["认识昇腾 310B", "了解边缘计算场景和开发板的基本能力。", "/book/chapter1.html"],
      ["认识 CANN 软件栈", "了解模型转换、执行和性能分析工具如何配合。", "/book/chapter2.html"],
      ["用视频文件做目标跟踪", "观察检测框和跟踪 ID，核对实际使用的模型与推理后端。", "/experiment/case2.html"],
    ],
  },
  {
    label: "迁移已有模型",
    steps: [
      ["了解模型转换与执行", "梳理从训练框架到板端推理的工具链。", "/book/chapter2.html"],
      ["迁移 PyTorch 模型", "检查设备、算子和数据类型，定位迁移中的差异。", "/book/chapter3.html"],
      ["走 MindSpore 路线", "核对模型交付格式与目标环境的条件。", "/book/chapter5.html"],
      ["用 PyACL 执行推理", "加载模型，准备输入输出，管理设备内存。", "/book/chapter4.html"],
      ["比较模型精度模式", "用相同样本比较转换前后的输出。", "/book/chapter9.html"],
    ],
  },
  {
    label: "优化已有应用",
    steps: [
      ["分段测量耗时", "先定位影响响应速度的环节。", "/book/chapter8.html"],
      ["排查媒体处理瓶颈", "查看 DVPP 解码、裁剪和缩放的处理路径。", "/book/chapter6.html"],
      ["排查算子瓶颈", "查阅算子开发流程及其适用条件。", "/book/chapter7.html"],
      ["比较精度与性能", "判断改变精度模式是否改善了当前应用。", "/book/chapter9.html"],
      ["记录优化和验收结果", "保留改动前后的输入、测量条件和结果。", "/book/chapter10.html"],
    ],
  },
];

const activeRoute = ref(0);
const textbookPdfDownloadUrl = __TEXTBOOK_PDF_DOWNLOAD_URL__;
const directory = [
  ["理论教程", "10 章", "模型迁移、推理、算子与量化", "/book/", "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14"],
  ["实践案例", "9 个项目", "从智能电子琴到聊天机器人", "/experiment/", "M9 3h6m-5 0v6L4 18q-1 3 2 3h12q3 0 2-3l-6-9V3M8 13h8"],
  ["附录", "11 篇", "环境配置、开发工具与故障排查", "/appendix/", "M5 3h14v18H5zM9 3v18M12 8h4m-4 4h3"],
  ["教学演示", "29 份课件", "在线翻阅章节图解与案例流程", "/presentation/", "M2 3h20M4 3v13h16V3M12 16v5m-4 0h8M10 7l5 2.5-5 2.5z"],
];
</script>

<template>
  <div class="course-home">
    <section class="intro" aria-labelledby="course-title">
      <div class="copy">
        <div class="eyebrow" lang="en">ASCEND 310B IN PRACTICE</div>
        <h1 id="course-title">昇腾<span>310B</span>实战</h1>
        <p class="subtitle">从入门到精通边缘计算与人工智能</p>
        <p class="summary">在开发板上运行第一个模型，检查推理结果。<br />再用目标跟踪等项目练习定位性能瓶颈。</p>
        <div class="actions">
          <RouterLink to="/book/">开始阅读 <span aria-hidden="true">→</span></RouterLink>
          <RouterLink to="/experiment/">浏览实践案例</RouterLink>
        </div>
        <a v-if="textbookPdfDownloadUrl" class="download" :href="textbookPdfDownloadUrl">下载教材 PDF ↓</a>
      </div>
      <img class="illustration" :src="$withBase('/clock-fish-ocean-v3.webp')" width="1057" height="1488"
        :srcset="$withBase('/clock-fish-ocean-v3-640.webp') + ' 640w, ' + $withBase('/clock-fish-ocean-v3.webp') + ' 1057w'"
        sizes="(max-width: 760px) calc(100vw - 3rem), (max-width: 1200px) 49vw, 565px"
        fetchpriority="high" alt="蓝背白斑的鲸鲨时钟鱼闭眼打盹，身下是数据波浪和昇腾 310B 芯片" />
    </section>

    <nav class="directory" aria-label="教程目录">
      <RouterLink v-for="[title, count, description, path, icon] in directory" :key="path" :to="path">
        <svg viewBox="0 0 24 24" width="25" height="25" aria-hidden="true"><path :d="icon" /></svg>
        <strong>{{ title }}</strong><span>{{ count }}</span>
        <p>{{ description }}</p>
      </RouterLink>
    </nav>

    <section class="paths" aria-labelledby="path-title">
      <div class="path-heading">
        <h2 id="path-title">从哪里开始</h2>
        <div class="choices" role="group" aria-label="选择学习目标">
          <button v-for="(route, index) in routes" :key="route.label"
            type="button" :aria-pressed="activeRoute === index" @click="activeRoute = index">
            {{ route.label }}
          </button>
        </div>
      </div>
      <ol aria-live="polite">
        <li v-for="[title, description, path] in routes[activeRoute].steps" :key="path">
          <RouterLink :to="path">
            <strong>{{ title }}</strong>
            <p>{{ description }}</p>
          </RouterLink>
        </li>
      </ol>
    </section>

    <div class="quote">
      <q lang="de">Ich kehre in mich selbst zurück, und finde eine Welt!</q>
      <span>我回到自己的内心，发现了一个世界！—— 歌德《少年维特的烦恼》5 月 22 日书信</span>
    </div>
    <div class="links">
      <span>周贤中个人维护的技术教程</span>
      <RouterLink to="/portfolio.html">作者简介</RouterLink>
      <a href="https://github.com/zhouxzh/Ascend310B">查看 GitHub 项目</a>
      <a href="mailto:zhouxzh@gdut.edu.cn">联系作者</a>
    </div>
  </div>
</template>

<style scoped>
.course-home {
  --accent: #205487;
  --hero-accent: #9acbff;
  --line: color-mix(in srgb, currentColor 14%, transparent);
  max-width: 72rem;
  margin: 1.5rem auto 3rem;
}
[data-theme="dark"] .course-home { --accent: #9acbff; }
.course-home p { margin: 0; line-height: 1.7; text-align: start; }
.course-home a { text-decoration: none; }
.intro {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  background: linear-gradient(115deg, #031628, #042338 60%, #031628);
  border-radius: 1.35rem;
  color: #ecfffc;
}
.copy { padding: clamp(2rem, 4vw, 3.8rem) 0 clamp(2rem, 4vw, 3.8rem) 5.5%; width: 48%; }
.eyebrow { color: var(--hero-accent); font: 700 .8rem/1.4 Arial, sans-serif; letter-spacing: .19em; }
.intro h1 {
  margin: 1rem 0 .65rem;
  color: #ecfffc;
  font: 900 clamp(2.6rem, 5.1vw, 4.5rem)/1.2 "Microsoft YaHei", "PingFang SC", sans-serif;
  white-space: nowrap;
}
.intro h1 span { margin-inline: .08em; color: var(--hero-accent); font-family: Bahnschrift, Arial, sans-serif; }
.intro .subtitle { font-size: clamp(1rem, 1.8vw, 1.53rem); letter-spacing: .035em; }
.intro .summary { max-width: 25em; margin-top: 1.35rem; color: #bfd4e0; text-wrap: pretty; }
.illustration {
  position: absolute;
  z-index: -1;
  inset: 0 0 0 auto;
  width: 49%;
  height: 100%;
  max-width: none;
  object-fit: cover;
  object-position: center 72%;
  mask-image: linear-gradient(to right, transparent, #000 25%);
}
.actions, .links, .path-heading, .choices, .quote { display: flex; align-items: center; flex-wrap: wrap; gap: 1rem; }
.actions { margin-top: 1.85rem; }
.actions a {
  padding: .72rem 1.25rem;
  color: #ecfffc;
  border: 1px solid #8ac7cf88;
  border-radius: .55rem;
  font-weight: 600;
}
.actions a:first-child { background: var(--hero-accent); color: #032637; border-color: transparent; }
.actions span { margin-left: .7rem; }
.actions a:hover { box-shadow: 0 0 0 3px #9acbff40; }
.intro .download { display: inline-block; margin-top: 1rem; color: var(--hero-accent); }
.directory, .paths ol { display: grid; padding: 0; list-style: none; }
.directory { grid-template-columns: repeat(4, 1fr); padding: 2rem 0; border-bottom: 1px solid var(--line); }
.directory a, .paths a { color: inherit; display: block; }
.directory a { padding-inline: 1.3rem; }
.directory a:first-child { padding-left: 0; }
.directory a + a { border-left: 1px solid var(--line); }
.directory svg { color: var(--accent); fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linejoin: round; stroke-linecap: round; vertical-align: -.35em; margin-right: .6rem; }
.directory strong, .paths strong { font-size: 1.12rem; }
.directory span { color: var(--accent); margin-left: .6rem; font-size: .85rem; white-space: nowrap; }
.directory p, .paths p, .links span, .quote span { color: var(--vp-c-text-mute); font-size: .92rem; }
.directory p, .paths p { margin-top: .45rem; }
.directory a:hover strong, .paths a:hover strong, .links a { color: var(--accent); }
.path-heading { justify-content: space-between; margin: 2rem 0 1.5rem; }
.paths h2 { margin: 0; padding: 0; border: 0; }
.choices { gap: .35rem; }
.choices button {
  font: inherit;
  font-size: .94rem;
  padding: .6rem .85rem;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  border-radius: .5rem;
}
.choices button:hover { background: var(--line); }
.choices button[aria-pressed="true"] { color: white; background: #205487; }
.paths ol { grid-auto-flow: column; grid-auto-columns: 1fr; gap: 1.2rem; counter-reset: step; }
.paths li { counter-increment: step; margin: 0; position: relative; }
.paths a::before {
  content: counter(step, decimal-leading-zero);
  display: grid;
  place-items: center;
  width: 2.25rem;
  height: 2.25rem;
  border-radius: 50%;
  margin-bottom: .85rem;
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 10%, transparent);
  font: 600 1rem monospace;
}
.paths li:not(:last-child)::after {
  content: "";
  position: absolute;
  top: 1.125rem;
  left: 2.65rem;
  right: -.8rem;
  border-top: 1px solid var(--line);
}
.quote { margin-top: 2.5rem; border-top: 1px solid var(--line); padding-top: 1.5rem; gap: .6rem 1rem; }
.quote q { color: var(--accent); font: italic 1.25rem Georgia, serif; quotes: "„" "“"; }
.links { margin-top: 1.5rem; }
.links span { margin-right: auto; }
@media (min-width: 961px) {
  .intro { display: flex; align-items: center; min-height: min(39vw, 29rem); }
}
@media (max-width: 960px) {
  .directory { grid-template-columns: 1fr 1fr; row-gap: 1.5rem; }
  .directory a:nth-child(odd) { border: 0; padding-left: 0; }
  .paths ol { grid-auto-flow: row; }
  .paths a { padding-left: 3.2rem; }
  .paths a::before { position: absolute; left: 0; }
  .paths li:not(:last-child)::after { inset: 2.55rem auto -.9rem 1.125rem; border-left: 1px solid var(--line); border-top: 0; }
  .actions { gap: .5rem; }
  .actions a { padding: .7rem .9rem; }
}
@media (max-width: 760px) {
  .course-home { margin-top: .8rem; }
  .intro { background: #021426; }
  .copy { padding: 1.9rem 1rem 0; width: auto; text-align: center; }
  .intro h1 { font-size: clamp(1.9rem, 10vw, 3.4rem); margin: .6rem 0 .35rem; }
  .intro .subtitle { font-size: clamp(.84rem, 4vw, 1.2rem); text-align: center; }
  .intro .summary { display: none; }
  .illustration { position: relative; display: block; width: 100%; height: auto; aspect-ratio: 1.15; object-position: center 74%; mask-image: linear-gradient(transparent, black 18%); }
  .actions { justify-content: center; margin-top: 1.1rem; }
  .actions a { font-size: .91rem; padding: .62rem .65rem; }
  .actions span { margin-left: .25rem; }
  .links span { width: 100%; }
  .directory { padding: 1.5rem 0; }
  .directory a { padding: 0 .65rem; }
  .directory span { display: block; margin: .25rem 0; }
  .choices { display: grid; width: 100%; grid-template-columns: repeat(3, 1fr); }
  .choices button { padding: .5rem .2rem; font-size: .85rem; text-wrap: balance; }
}
</style>
