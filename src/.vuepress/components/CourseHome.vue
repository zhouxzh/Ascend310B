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
  ["理论教程", "10 章", "框架迁移、推理、算子与量化", "/book/"],
  ["实践案例", "9 个项目", "从智能电子琴到聊天机器人", "/experiment/"],
  ["教学演示", "29 份课件", "在线翻阅章节图解与案例流程", "/presentation/"],
  ["附录", "11 篇", "环境配置、开发工具与故障排查", "/appendix/"],
];
</script>

<template>
  <div class="course-home">
    <section class="intro" aria-labelledby="course-title">
      <div class="copy">
        <div class="topic">
          <q lang="de">Im Anfang war die Tat!</q>
          <span>一切始于行动。—— 歌德《浮士德》第一部</span>
        </div>
        <h1 id="course-title">昇腾<span>310B</span>实战<span class="subtitle">——从入门到精通边缘计算</span></h1>
        <p>从一次板端推理开始，跟踪数据怎样变成结果，再用可重复的实验检查模型输出、定位性能瓶颈。</p>
        <div class="actions">
          <RouterLink to="/book/">阅读前言与学习路线　→</RouterLink>
          <RouterLink to="/experiment/">浏览实践案例</RouterLink>
          <a v-if="textbookPdfDownloadUrl" :href="textbookPdfDownloadUrl">下载教材 PDF</a>
        </div>
      </div>
      <div class="illustration" aria-hidden="true">
        <div class="board">
          <div v-for="side in 4" :key="side" class="bus" :style="{ transform: 'rotate(' + side * 90 + 'deg)' }">
            <i v-for="pin in 9" :key="pin"></i>
          </div>
          <div class="chip">310B</div>
        </div>
      </div>
    </section>

    <nav class="directory" aria-label="教程目录">
      <RouterLink v-for="[title, count, description, path] in directory" :key="path" :to="path">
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

    <div class="links">
      <span>周贤中个人维护的技术教程</span>
      <RouterLink to="/portfolio.html">作者简介</RouterLink>
      <a href="https://github.com/zhouxzh/Ascend310B">查看 GitHub 项目</a>
    </div>
  </div>
</template>

<style scoped>
.course-home {
  --accent: #087967;
  --line: color-mix(in srgb, currentColor 15%, transparent);
  max-width: 69rem;
  margin: 2rem auto;
}

[data-theme="dark"] .course-home { --accent: #80e4d1; }
.course-home p { margin: 0; line-height: 1.75; }
.course-home a { text-decoration: none; }
.intro {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: clamp(2rem, 5vw, 4.2rem);
  border-radius: 1.4rem;
  background: radial-gradient(ellipse at 80% 55%, #075562, transparent 46%), #091e32;
  color: #fff;
}

.copy { width: 54%; }
.topic { display: grid; gap: .35rem; padding-left: .9rem; border-left: 2px solid #7ef1d5; }
.topic q { color: #9deede; font: italic 1.35rem/1.25 Georgia, serif; quotes: "„" "“"; }
.topic span { color: #c5d9e2; font-size: .85rem; }
.intro h1 {
  margin: 1.15rem 0;
  font-size: clamp(2.5rem, 5.1vw, 4.6rem);
  line-height: 1.15;
  letter-spacing: -.045em;
  color: white;
}
.intro h1 span:first-child { margin-inline: .1em; color: #7ef1d5; }
.intro .subtitle {
  display: block;
  margin-top: .48em;
  font-size: .45em;
  letter-spacing: .015em;
  line-height: 1.4;
}
.intro p { max-width: 27em; color: #d1dfe9; font-size: 1.08rem; }
.actions, .links, .path-heading, .choices { display: flex; align-items: center; flex-wrap: wrap; gap: 1rem; }
.actions { margin-top: 2rem; }
.actions a {
  padding: .75rem 1.15rem;
  color: white;
  border: 1px solid #ffffff60;
  border-radius: .6rem;
  font-weight: 600;
}
.actions a:first-child { background: #89f0da; color: #082836; border-color: transparent; }
.actions a:hover { box-shadow: 0 0 0 3px #89f0da40; }

.illustration {
  position: absolute;
  z-index: -1;
  inset: 0 0 0 50%;
  display: grid;
  place-items: center;
  overflow: hidden;
  mask-image: linear-gradient(to right, transparent, black 22%);
}
.board {
  position: relative;
  display: grid;
  place-items: center;
  width: clamp(11rem, 18vw, 16rem);
  aspect-ratio: 1;
  transform: rotateX(48deg) rotateZ(-36deg);
  background: #0e4655;
  box-shadow: 0 0 0 1px #93f6df99, -10px 14px #06232d, -11px 15px #57e0d4, 0 0 90px #38e8c660;
  border-radius: 6%;
}
.bus {
  position: absolute;
  inset: 4%;
  display: flex;
  justify-content: space-evenly;
}
.bus i {
  width: 3%;
  height: 5%;
  position: relative;
  background: #b3e5de;
  box-shadow: 0 0 6px #7fffd4;
}
.bus i::before {
  content: "";
  position: absolute;
  left: 45%;
  bottom: 100%;
  width: 1px;
  height: 24rem;
  background: linear-gradient(#139db300, #78eed8aa);
}
.bus i:nth-child(3n)::before { height: 5rem; background: #67ddcf; box-shadow: 0 -4px 6px #51fff0; }
.bus i:nth-child(3n)::after {
  content: "";
  position: absolute;
  bottom: calc(100% + 5rem);
  width: 100%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: #abfff1;
  box-shadow: 0 0 12px #6efae5;
}
.chip {
  position: relative;
  display: grid;
  place-items: center;
  width: 68%;
  aspect-ratio: 1;
  background: linear-gradient(135deg, #42778a, #18394e 48%, #102939);
  border: 2px solid #a1e5e4;
  border-radius: 8%;
  outline: 1px solid #72d2cd88;
  outline-offset: .52rem;
  box-shadow: -7px 9px 0 #081b2a, inset 0 0 0 5px #152b3999, inset 0 0 32px #68e3db55;
  font: bold clamp(2rem, 3.5vw, 3.2rem) monospace;
  letter-spacing: .04em;
}

.directory, .paths ol { display: grid; padding: 0; list-style: none; }
.directory { grid-template-columns: repeat(4, 1fr); padding: 2rem 0; border-bottom: 1px solid var(--line); }
.directory a, .paths a { color: inherit; display: block; }
.directory a { padding-inline: 1.3rem; }
.directory a:first-child { padding-left: 0; }
.directory a + a { border-left: 1px solid var(--line); }
.directory strong, .paths strong { font-size: 1.18rem; }
.directory span { color: var(--accent); margin-left: .65rem; font-size: .85rem; }
.directory p, .paths p, .links span { color: var(--vp-c-text-mute); font-size: .93rem; }
.directory p, .paths p { margin-top: .45rem; }
.directory a:hover strong, .paths a:hover strong, .links a { color: var(--accent); }
.path-heading { justify-content: space-between; margin: 2rem 0 1.5rem; }
.paths h2 { margin: 0; padding: 0; border: 0; }
.choices { gap: .35rem; }
.choices button {
  font: inherit;
  font-size: .94rem;
  padding: .55rem .85rem;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  border-radius: .5rem;
}
.choices button:hover { background: var(--line); }
.choices button[aria-pressed="true"] { color: white; background: #077667; }
.paths ol { grid-template-columns: repeat(3, 1fr); gap: 1rem; counter-reset: step; }
.paths li { counter-increment: step; margin: 0; }
.paths a {
  box-sizing: border-box;
  height: 100%;
  padding: 1.4rem;
  background: color-mix(in srgb, var(--accent) 5%, transparent);
  border-radius: .8rem;
}
.paths a::before {
  content: counter(step, decimal-leading-zero) "   →";
  display: block;
  margin-bottom: 1rem;
  color: var(--accent);
  font: 600 1rem monospace;
}
.links { margin-top: 2rem; }
.links span { margin-right: auto; }

@media (max-width: 960px) {
  .directory { grid-template-columns: 1fr 1fr; row-gap: 1.5rem; }
  .directory a:nth-child(odd) { border: 0; padding-left: 0; }
}
@media (max-width: 720px) {
  .intro { padding: 1.55rem 1.25rem 0; }
  .intro h1 { font-size: clamp(1.95rem, 9.4vw, 3.5rem); }
  .intro p { font-size: 1rem; }
  .illustration { position: relative; inset: auto; height: 12rem; mask-image: linear-gradient(transparent, black 25%); }
  .board { width: 8.5rem; }
  .copy, .links span { width: 100%; }
  .actions { gap: .5rem; margin-top: 1.15rem; }
  .actions a { font-size: .93rem; padding: .6rem .65rem; }
  .directory a { padding: 0 .65rem; }
  .directory span { display: block; margin: .2rem 0; }
  .paths ol { grid-template-columns: 1fr; }
  .choices { display: grid; width: 100%; grid-template-columns: repeat(3, 1fr); }
  .choices button { padding: .5rem .2rem; font-size: .85rem; text-wrap: balance; }
}
</style>
