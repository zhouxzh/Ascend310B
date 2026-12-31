import { hopeTheme } from "vuepress-theme-hope";

import navbar from "./navbar.js";
import sidebar from "./sidebar.js";
import { vuepressSite } from "../../scripts/site-config.mjs";

const site = vuepressSite();
const filingLinks = site.hostname === "https://310b.cn"
  ? `<a href="https://beian.miit.gov.cn/">粤ICP备2026213282号-1</a><a class="police-filing" href="https://beian.mps.gov.cn/#/query/webSearch?code=44040302000752" rel="noreferrer" target="_blank"><img src="${site.base}police-filing.png" alt="" width="18" height="20">粤公网安备44040302000752号</a>`
  : "";

export default hopeTheme({
  hostname: site.hostname,

  author: {
    name: "Xianzhong Zhou",
    url: `${site.hostname}${site.base}book/`,
  },

  logo: "/clock-fish-whale-80.webp",

  repo: "zhouxzh/Ascend310B",

  docsDir: "src",

  // 导航栏
  navbar,

  // 侧边栏
  sidebar,

  // 页脚
  footer: `<a class="book-brand" href="${site.base}"><img src="${site.base}clock-fish-whale-80.webp" alt="" width="32" height="32">昇腾310B实战</a>${filingLinks}`,
  copyright: `© 2025–<span data-book-year>${new Intl.DateTimeFormat("en", { year: "numeric", timeZone: "Asia/Shanghai" }).format(new Date())}</span> 周贤中`,
  displayFooter: true,
  plugins: {
    copyCode: { showInMobile: true },
  },

  // // 加密配置
  // encrypt: {
  //   config: {
  //     "/demo/encrypt.html": {
  //       hint: "Password: 1234",
  //       password: "1234",
  //     },
  //   },
  // },

  // 多语言配置
  // metaLocales: {
  //   editLink: "在 GitHub 上编辑此页",
  // },

  // 如果想要实时查看任何改变，启用它。注: 这对更新性能有很大负面影响
  // hotReload: true,

  // 此处开启了很多功能用于演示，你应仅保留用到的功能。
  markdown: {
    align: true,
    attrs: true,
    codeTabs: true,
    component: true,
    demo: true,
    figure: true,
    // gfm: true,
    imgLazyload: true,
    obsidianImgSize: true,
    imgSize: true,
    include: true,
    mark: true,
    plantuml: true,
    spoiler: true,
    stylize: [
      {
        matcher: "Recommended",
        replacer: ({ tag }) => {
          if (tag === "em")
            return {
              tag: "Badge",
              attrs: { type: "tip" },
              content: "Recommended",
            };
        },
      },
    ],
    sub: true,
    sup: true,
    tabs: true,
    tasklist: true,
    vPre: true,

    // 取消注释它们如果你需要 TeX 支持
    math: {
      // 启用前安装 katex
      type: "katex",
      // 或者安装 mathjax-full
      // type: "mathjax",
    },

    // math: true,

    // 如果你需要幻灯片，安装 @vuepress/plugin-revealjs 并取消下方注释
    // revealjs: {
    //   plugins: ["highlight", "math", "search", "notes", "zoom"],
    // },

    // 在启用之前安装 chart.js
    // chartjs: true,

    // insert component easily

    // 在启用之前安装 echarts
    // echarts: true,

    // 在启用之前安装 flowchart.ts
    // flowchart: true,

    // 启用 Mermaid 图表支持
    mermaid: true,

    // playground: {
    //   presets: ["ts", "vue"],
    // },

    // 在启用之前安装 @vue/repl
    // vuePlayground: true,

    // 在启用之前安装 sandpack-vue3
    // sandpack: true,
  },

  // 在这里配置主题提供的插件
  // plugins: {
  //   // 注意: 仅用于测试! 你必须自行生成并在生产环境中使用自己的评论服务
  //   comment: {
  //     provider: "Giscus",
  //     repo: "vuepress-theme-hope/giscus-discussions",
  //     repoId: "R_kgDOG_Pt2A",
  //     category: "Announcements",
  //     categoryId: "DIC_kwDOG_Pt2M4COD69",
  //   },

  //   components: {
  //     components: ["Badge", "VPCard"],
  //   },

  //   icon: {
  //     prefix: "fa6-solid:",
  //   },

  //   // 如果你需要 PWA。安装 @vuepress/plugin-pwa 并取消下方注释
  //   // pwa: {
  //   //   favicon: "/favicon.ico",
  //   //   cacheHTML: true,
  //   //   cacheImage: true,
  //   //   appendBase: true,
  //   //   apple: {
  //   //     icon: "/assets/icon/apple-icon-152.png",
  //   //     statusBarColor: "black",
  //   //   },
  //   //   msTile: {
  //   //     image: "/assets/icon/ms-icon-144.png",
  //   //     color: "#ffffff",
  //   //   },
  //   //   manifest: {
  //   //     icons: [
  //   //       {
  //   //         src: "/assets/icon/chrome-mask-512.png",
  //   //         sizes: "512x512",
  //   //         purpose: "maskable",
  //   //         type: "image/png",
  //   //       },
  //   //       {
  //   //         src: "/assets/icon/chrome-mask-192.png",
  //   //         sizes: "192x192",
  //   //         purpose: "maskable",
  //   //         type: "image/png",
  //   //       },
  //   //       {
  //   //         src: "/assets/icon/chrome-512.png",
  //   //         sizes: "512x512",
  //   //         type: "image/png",
  //   //       },
  //   //       {
  //   //         src: "/assets/icon/chrome-192.png",
  //   //         sizes: "192x192",
  //   //         type: "image/png",
  //   //       },
  //   //     ],
  //   //     shortcuts: [
  //   //       {
  //   //         name: "Demo",
  //   //         short_name: "Demo",
  //   //         url: "/demo/",
  //   //         icons: [
  //   //           {
  //   //             src: "/assets/icon/guide-maskable.png",
  //   //             sizes: "192x192",
  //   //             purpose: "maskable",
  //   //             type: "image/png",
  //   //           },
  //   //         ],
  //   //       },
  //   //     ],
  //   //   },
  //   // },
  // },
});
