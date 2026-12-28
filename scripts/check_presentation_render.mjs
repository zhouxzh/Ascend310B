import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import puppeteer from "puppeteer";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(scriptDir, "..");
const presentationDir = path.join(
  repoRoot,
  "src",
  ".vuepress",
  "public",
  "presentation",
);

const args = process.argv.slice(2);
const includeArchive = args.includes("--include-archive");
const jsonOutput = args.includes("--json");
const deckIndex = args.indexOf("--deck");
const deckFilter =
  deckIndex >= 0 && args[deckIndex + 1]
    ? path.basename(args[deckIndex + 1]).replace(/\.(?:md|html)$/u, "")
    : "";

const builtFiles = fs.existsSync(presentationDir)
  ? fs
      .readdirSync(presentationDir)
      .filter((name) => name.endsWith(".html"))
      .sort()
  : [];
let files = includeArchive
  ? builtFiles
  : builtFiles.filter((name) => !name.startsWith("legacy-"));
if (deckFilter !== "") {
  files = files.filter((name) => name === `${deckFilter}.html`);
}

const issues = [];
let slides = 0;

function finish(code) {
  if (jsonOutput) {
    console.log(
      JSON.stringify({
        files: files.length,
        slides,
        issues,
      }),
    );
  } else if (code === 0) {
    console.log(
      `已渲染核对 ${files.length} 份${includeArchive ? "（含旧版归档）" : ""}放映页，共 ${slides} 页。`,
    );
    console.log("未发现 1280×720 页面裁切、正文侵入固定栏、自动缩字或图片加载失败。");
  } else {
    console.error(`发现 ${issues.length} 个渲染问题：`);
    for (const issue of issues) {
      console.error(`  x ${issue.file} 第 ${issue.page} 页${issue.detail}`);
    }
  }
  process.exitCode = code;
}

if (files.length === 0) {
  issues.push({
    file: deckFilter === "" ? "(presentation)" : `${deckFilter}.html`,
    page: 0,
    type: "no-decks",
    detail:
      deckFilter === ""
        ? "没有已构建的放映页；先运行 pnpm run docs:slides。"
        : `没有找到 ${deckFilter}.html；先运行 pnpm run docs:slides。`,
  });
  finish(1);
} else {
  const chromeCandidates = [
    process.env.PUPPETEER_EXECUTABLE_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
  ].filter(Boolean);
  const executablePath = chromeCandidates.find((candidate) =>
    fs.existsSync(candidate),
  );
  const browser = await puppeteer.launch({
    headless: true,
    ...(executablePath ? { executablePath } : {}),
    args: ["--no-sandbox", "--disable-setuid-sandbox"],
  });

  try {
    for (const file of files) {
      const page = await browser.newPage();
      await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
      await page.goto(pathToFileURL(path.join(presentationDir, file)).href, {
        waitUntil: "load",
      });
      await page.evaluate(() => document.fonts.ready);
      const result = await page.evaluate((checkProjection) => {
        const title = document.querySelector("section.cover h1")?.textContent.trim();
        let previousTopic;
        function projectionIssues(section) {
          if (!checkProjection) return [];
          const problems = [];
          const header = section.querySelector("header");
          if (section.classList.contains("cover")) {
            if (header?.offsetHeight) problems.push("封面重复显示章节页眉");
          } else {
            const topic = header?.querySelector("strong")?.textContent.trim();
            const chapter = header?.textContent.split("›")[0].trim();
            if (!header?.offsetHeight || chapter !== title || !topic || topic === title) {
              problems.push("页眉须显示封面章名和当前小节名");
            }
            if (section.classList.contains("section") && previousTopic === topic) {
              problems.push("分节页没有切换导航小节");
            }
            if (header && (header.offsetHeight > 44 || header.offsetLeft + header.scrollWidth > section.clientWidth - 48)) {
              problems.push("页眉过长，请精简小节名");
            }
            previousTopic = topic;
          }
          if (section.querySelector(".source, footer") ||
              [...section.querySelectorAll("p, div, figcaption, li, a")].some((item) =>
                /^(?:来源|出处|图源|图片来源|参考资料|教材原文|配套教材|对应教材|源码链接|图片|教材|源码)[：:]|^(?:教材原文|配套教材|对应教材)$/u.test(item.textContent.trim()) ||
                item.matches('a[href*="310b.cn/book/"], a[href*="310b.cn/experiment/"], a[href*="310b.cn/appendix/"], a[href*="github.com/zhouxzh/Ascend310B/blob/"]'))) {
            problems.push("放映页禁止出处栏、教材或源码引用，追溯信息请放入讲师备注");
          }
          // 使用版面坐标，避免非当前页的放映变换影响测量。
          const content = [...section.children].filter(
            (item) => !item.matches("header, footer"),
          );
          const top = Math.min(...content.map((item) => item.offsetTop));
          const bottom = Math.max(...content.map((item) => item.offsetTop + item.offsetHeight));
          if (header && top < header.offsetTop + header.offsetHeight + 10) {
            problems.push("正文距页眉不足 10px");
          }
          if (bottom > section.clientHeight - 56) {
            problems.push("正文侵入页码区域");
          }
          if (section.querySelector("marp-pre, [data-auto-scaling]")) {
            problems.push("存在自动缩放元素，请关闭缩放并按内容拆页");
          }
          for (const item of section.querySelectorAll("pre, pre code, table, th, td, p, li")) {
            if (item.closest("header, footer, figcaption")) continue;
            const minimum = item.closest("pre, table") ? 30 : 32;
            if (parseFloat(getComputedStyle(item).fontSize) < minimum) {
              problems.push(`${item.localName} 字号小于 ${minimum}px`);
              break;
            }
          }
          return problems;
        }
        const sections = [...document.querySelectorAll("section")];
        const topics = new Set(sections.slice(1).map((section) => section.querySelector("header strong")?.textContent.trim()).filter(Boolean));
        if (checkProjection && sections.length > 2 && topics.size < 2) {
          throw new Error(title + " 缺少随教学进度切换的小节导航");
        }
        return sections.map((section, index) => ({
          index: index + 1,
          projection: projectionIssues(section),
          clientWidth: section.clientWidth,
          clientHeight: section.clientHeight,
          scrollWidth: section.scrollWidth,
          scrollHeight: section.scrollHeight,
          images: [...section.querySelectorAll("img")].map((image) => ({
            src: image.getAttribute("src"),
            complete: image.complete,
            naturalWidth: image.naturalWidth,
          })),
        }));
      }, !file.startsWith("legacy-"));
      slides += result.length;
      for (const slide of result) {
        for (const detail of slide.projection) {
          issues.push({ file, page: slide.index, type: "projection", detail });
        }
        if (slide.scrollHeight > slide.clientHeight + 1) {
          issues.push({
            file,
            page: slide.index,
            type: "overflow-y",
            detail: `纵向溢出 ${slide.scrollHeight}px > ${slide.clientHeight}px`,
          });
        }
        if (slide.scrollWidth > slide.clientWidth + 1) {
          issues.push({
            file,
            page: slide.index,
            type: "overflow-x",
            detail: `横向溢出 ${slide.scrollWidth}px > ${slide.clientWidth}px`,
          });
        }
        for (const image of slide.images) {
          if (!image.complete || image.naturalWidth === 0) {
            issues.push({
              file,
              page: slide.index,
              type: "image-missing",
              detail: `图片未加载：${image.src}`,
            });
          }
        }
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }

  finish(issues.length === 0 ? 0 : 1);
}
