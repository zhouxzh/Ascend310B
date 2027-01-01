import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { siteConfig, sites } from "./site-config.mjs";
import { presentationCatalog } from "../src/presentation/catalog.mjs";
import { collectEditionFindings } from "../tools/chatgpt-plugin-ascend310b-writing/lib/book/edition.js";

export function checkSite(id) {
  const { hostname, base, output, allowPublicationDownloads } = siteConfig(id);
  const prefix = hostname + base;
  const files = new Set(readdirSync(output, { recursive: true }).map(f => f.replaceAll("\\", "/")));
  const read = file => readFileSync(path.join(output, file), "utf8");
  const pages = new Map();
  const errors = new Set();
  for (const issue of collectEditionFindings(process.cwd(), output)) {
    errors.add(issue.file + " " + issue.message);
  }
  let links = 0;
  const publicationFile = /(?:\.pdf|(?:^|\/)chapter-pdfs\.zip)$/i;
  const downloadableFile = /\.(?:pdf|zip|7z|rar|tar|gz)$/i;
  for (const f of files) {
    if (!allowPublicationDownloads && downloadableFile.test(f)) {
      errors.add(`${f}（站点构建不得包含可下载的 PDF 或压缩包）`);
    }
    if (!f.endsWith(".html")) continue;
    const content = read(f);
    const ids = new Set(Array.from(content.matchAll(/\sid="([^"]+)"/g), m => m[1]));
    pages.set(f, { content, ids });
  }
  for (const [file, { content }] of pages) {
    for (const [, raw] of content.matchAll(/<(?:img|script|link|a)\b[^>]*?\b(?:src|href)="([^"]+)"/gi)) {
      if (/^(?:data:|mailto:|tel:|javascript:|#)/i.test(raw)) continue;
      const url = new URL(raw.replaceAll("&amp;", "&"), prefix + file);
      if (!allowPublicationDownloads && publicationFile.test(decodeURIComponent(url.pathname))) {
        errors.add(`${file} → ${raw}（站点不得指向 PDF 或分册下载）`);
      }
      if (!Object.values(sites).some(s => s.hostname === url.origin)) continue;
      links++;
      const fail = message => errors.add(`${file} → ${raw}（${message}）`);
      if (!url.href.startsWith(prefix)) {
        fail("跳出本站");
        continue;
      }
      let target = decodeURIComponent(url.pathname.slice(base.length));
      if (!target || target.endsWith("/")) target += "index.html";
      if (!files.has(target)) fail("目标不存在");
      else if (url.hash && pages.has(target) &&
               !pages.get(target).ids.has(decodeURIComponent(url.hash.slice(1)))) fail("锚点不存在");
    }
  }
  for (const entry of presentationCatalog) {
    if (!pages.has(`presentation/${entry.slug}.html`)) errors.add(`缺少课件 ${entry.slug}`);
  }
  if (!pages.has("index.html") || !pages.has("presentation/index.html")) errors.add("缺少首页或课件目录");
  if (existsSync(path.join(output, "CNAME"))) errors.add("构建目录不能包含 CNAME");
  if (!read("robots.txt").includes(prefix + "sitemap.xml")) errors.add("robots.txt 站点地图地址不符");
  const urls = Array.from(read("sitemap.xml").matchAll(/<loc>([^<]+)<\/loc>/g), m => m[1]);
  if (!urls.length || urls.some(url => !url.startsWith(prefix))) errors.add("站点地图域名或路径不符");
  if (errors.size) throw new Error([...errors].join("\n"));
  console.log(`[${id}] 已核对 ${pages.size} 个 HTML 文件、${links} 个站内引用和站点地图。`);
}
