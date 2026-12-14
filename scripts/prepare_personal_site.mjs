import { readdir, readFile, writeFile } from "node:fs/promises";

const base = "/courses/ascend310b/";
const site = "https://zhouxianzhong.cn";
const sourceRevision = process.argv[2];

if (!/^[a-f0-9]{40}$/.test(sourceRevision ?? "")) {
  throw new Error("Pass the 40-character Ascend310B source commit SHA.");
}

async function rewrite(file, transform) {
  const source = await readFile(file, "utf8");
  const output = transform(source);
  if (output !== source) await writeFile(file, output);
}

await rewrite("src/.vuepress/theme.ts", (source) =>
  source.replace(/https:\/\/310b\.cn\/book\//g, site + base + "book/")
    .replace(/https:\/\/310b\.cn\b/g, site),
);

for (const entry of await readdir("src", { recursive: true, withFileTypes: true })) {
  if (!entry.isFile() || !entry.name.endsWith(".md")) continue;
  const parent = entry.parentPath.replaceAll("\\", "/");
  if (parent.split("/").includes(".vuepress")) continue;

  await rewrite(`${parent}/${entry.name}`, (source) =>
    source.replace(/https:\/\/310b\.cn(?=\/|[)"\s<]|$)\/?/g, site + base),
  );
}

await rewrite("scripts/sync_presentation_readme.mjs", (source) =>
  source.replace('"https://310b.cn"', JSON.stringify(base.slice(0, -1))),
);
await rewrite("src/presentation/README.md", (source) =>
  source.replaceAll(
    "](./catalog.mjs)",
    `](https://github.com/zhouxzh/Ascend310B/blob/${sourceRevision}/src/presentation/catalog.mjs)`,
  ),
);
await rewrite("src/presentation/26-case7.md", (source) =>
  source.replaceAll('href="/experiment/', `href="${base}experiment/`),
);
