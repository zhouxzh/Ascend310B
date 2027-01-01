import { spawnSync } from "node:child_process";
import { siteConfig } from "./site-config.mjs";
import { checkSite } from "./check-site.mjs";

const target = process.argv[2];
const ids = target === "all" ? ["github", "310b"] : [target];
const run = (args, env = process.env) => {
  const result = spawnSync(process.execPath, [process.env.npm_execpath, ...args], {
    env, stdio: "inherit",
  });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
};

for (const id of ids) siteConfig(id);
// Both release targets render Git timestamps in the textbook's time zone.
process.env.TZ = "Asia/Shanghai";
const history = spawnSync("git", ["rev-parse", "--is-shallow-repository"], { encoding: "utf8" });
if (history.status !== 0 || history.stdout.trim() !== "false") {
  throw new Error("发布构建需要完整的 Git 历史以计算文章日期和贡献者。浅克隆请先运行 git fetch --unshallow。");
}
// 两站共用相对路径的 Marp 放映版，先生成和检查一次，再串行构建 VuePress。
run(["run", "docs:slides:prepare"]);
for (const id of ids) {
  const { hostname, base, output } = siteConfig(id);
  console.log(`[${id}] ${hostname}${base} → ${output}`);
  run(["exec", "vuepress-vite", "build", "src", "--dest", output], {
    ...process.env, DOCS_SITE: id, VUEPRESS_BASE: base,
  });
  checkSite(id);
}
