export const sites = {
  github: { hostname: "https://310b.asia", base: "/", port: 8181, allowPublicationDownloads: true },
  "310b": { hostname: "https://310b.cn", base: "/", port: 8182, allowPublicationDownloads: false },
};

export function siteConfig(id) {
  if (!Object.hasOwn(sites, id)) throw new Error("请选择 github 或 310b");
  return { ...sites[id], output: `dist/${id}` };
}

// 本地开发与传统构建保留 VUEPRESS_BASE，指定站点时以站点配置为准。
export function vuepressSite() {
  const id = process.env.DOCS_SITE;
  if (id) return siteConfig(id);
  const base = process.env.VUEPRESS_BASE || "/";
  const site = base === sites.github.base ? sites.github : sites["310b"];
  return { hostname: site.hostname, base, allowPublicationDownloads: false };
}
