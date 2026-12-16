import { createServer } from "node:http";
import { createReadStream, realpathSync, statSync } from "node:fs";
import path from "node:path";
import { siteConfig } from "./site-config.mjs";

const id = process.argv[2];
const { output, base, port } = siteConfig(id);
if (!statSync(path.join(output, "index.html"), { throwIfNoEntry: false })?.isFile()) {
  throw new Error(`请先执行 pnpm docs:build:${id}`);
}
const root = realpathSync(output);
const types = {
  html: "text/html; charset=utf-8", css: "text/css", js: "text/javascript",
  mjs: "text/javascript", json: "application/json", svg: "image/svg+xml",
  png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp",
  gif: "image/gif", ico: "image/x-icon", woff: "font/woff", woff2: "font/woff2",
  ttf: "font/ttf", xml: "application/xml", pdf: "application/pdf",
  wasm: "application/wasm", mp4: "video/mp4", wav: "audio/wav",
};

createServer((req, res) => {
  if (!["GET", "HEAD"].includes(req.method)) return res.writeHead(405).end();
  try {
    const url = new URL(req.url, "http://localhost");
    if (url.pathname === "/" && base !== "/" || url.pathname === base.slice(0, -1)) {
      return res.writeHead(302, { Location: base + url.search }).end();
    }
    if (!url.pathname.startsWith(base)) return res.writeHead(404).end();
    const relative = decodeURIComponent(url.pathname.slice(base.length));
    if (relative.includes("\\") || relative.includes(":") || relative.split("/").includes("..")) {
      return res.writeHead(400).end();
    }
    let file = path.join(root, relative);
    if (statSync(file).isDirectory()) {
      if (!url.pathname.endsWith("/")) {
        return res.writeHead(301, { Location: url.pathname + "/" + url.search }).end();
      }
      file = path.join(file, "index.html");
    }
    file = realpathSync(file);
    if (!file.startsWith(root + path.sep) || !statSync(file).isFile()) return res.writeHead(404).end();
    res.writeHead(200, {
      "Content-Type": types[path.extname(file).slice(1).toLowerCase()] || "application/octet-stream",
      "Cache-Control": "no-store",
    });
    if (req.method === "HEAD") return res.end();
    createReadStream(file).on("error", () => res.destroy()).pipe(res);
  } catch {
    res.writeHead(404).end();
  }
}).listen(port, "127.0.0.1", () => console.log(`[${id}] http://127.0.0.1:${port}${base}`));
