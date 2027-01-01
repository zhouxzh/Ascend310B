import { viteBundler } from '@vuepress/bundler-vite'
import { defineUserConfig } from "vuepress";
import { rm } from "node:fs/promises";
// import { hopeTheme } from "vuepress-theme-hope";
import markdownItAttrs from 'markdown-it-attrs';

import theme from "./theme.js";

import { vuepressSite } from "../../scripts/site-config.mjs";
const site = vuepressSite();
const base = site.base as `/${string}`;

export default defineUserConfig({
  base,
  // 本版教材统一署名，完整贡献记录保留在 Git 中。日期仍按文件历史计算。
  extendsPage(page) {
    const git = page.data.git as { createdTime?: number; contributors?: { name: string; email: string }[] } | undefined;
    if (git?.contributors) git.contributors = [{ name: "周贤中", email: "zhouxzh@gdut.edu.cn" }];
    if (git?.createdTime) {
      const first = new Date(git.createdTime);
      page.frontmatter.date = first;
      page.date = new Intl.DateTimeFormat("sv-SE", {
        timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
      }).format(first);
    }
  },
  async onGenerated(app) {
    if (site.hostname !== "https://310b.cn") {
      await rm(app.dir.dest("police-filing.png"), { force: true });
    }
  },

  // Numbered presentation Markdown files are Marp sources. Their generated
  // HTML is copied into the public directory and must not be rebuilt as
  // ordinary VuePress pages at the same output path.
  pagePatterns: [
    "**/*.md",
    "!presentation/[0-9][0-9]-*.md",
    "!presentation/legacy-*.md",
    "!.vuepress",
    "!node_modules",
  ],

  head: [
    ["link", { rel: "icon", type: "image/svg+xml", href: `${base}clock-fish-whale.svg` }],
  ],

  lang: "zh-CN",
  title: "昇腾310B实战",
  description: "基于昇腾310B的边缘计算与人工智能推理部署开源教材",

  bundler: viteBundler({
    viteOptions: {
      define: {
        __TEXTBOOK_PDF_DOWNLOAD_URL__: JSON.stringify(site.allowPublicationDownloads
          ? "https://github.com/zhouxzh/Ascend310B/releases/latest/download/ascend310-textbook.pdf"
          : ""),
      },
      server: {
        watch: {
          // Atomic writers (and another agent editing case9) create locked
          // .tmpdir/.tmp files under src/experiment. Watching them makes Vite
          // die with EBUSY; generated dist files are also not source.
          ignored: [
            "**/.*.tmpdir/**",
            "**/*.tmp",
            "**/.vuepress/dist/**",
          ],
        },
      },
    },
    vuePluginOptions: {},
  }),

  theme,

  // 和 PWA 一起启用
  // shouldPrefetch: false,
  plugins: [
    //markdownImagePlugin({
      // size: true,
      // obsidianSize: true,
    // }),
  ],
  extendsMarkdown: (md) => {
    md.use(markdownItAttrs);
    const renderImage = md.renderer.rules.image;
    md.renderer.rules.image = (tokens, index, options, env, renderer) => {
      const token = tokens[index];
      const image = renderImage?.(tokens, index, options, env, renderer)
        ?? renderer.renderToken(tokens, index, options);
      const cover = token.attrGet("data-brand-cover");
      if (!cover) return image;
      const width = token.attrGet("width");
      if (!width || !/^\d+%$/.test(width)) throw new Error("实物照片遮盖需要百分比宽度");
      const polygons = cover.split(";").map((entry) => {
        const match = /^([a-f\d]{6}):((?:\d{1,3},\d{1,3} ){2,}\d{1,3},\d{1,3})$/i.exec(entry);
        if (!match) throw new Error("实物照片遮盖坐标无效");
        return '<polygon fill="#' + match[1] + '" points="' + match[2] + '"/>';
      }).join("");
      return '<span class="textbook-photo" style="--textbook-photo-width:' + width + '">' + image +
        '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">' +
        polygons + '</svg></span>';
    };
    md.renderer.rules.textbook_figure_group = (tokens, index, options, env, renderer) => {
      const { panels, caption, detail } = tokens[index].meta;
      const content = panels.map((panel: typeof tokens[number], panelIndex: number) => {
        const letter = String.fromCharCode(97 + panelIndex);
        return '<div class="textbook-figure-panel"><span class="textbook-panel-letter">(' + letter +
          ')</span><div class="textbook-panel-media">' + renderer.renderInline([panel], options, env) +
          '</div><p class="textbook-panel-title">' + md.utils.escapeHtml(panel.content) + '</p></div>';
      }).join("");
      return '<figure class="textbook-figure-group' + (detail ? ' textbook-figure-detail' : '') +
        '"><div class="textbook-figure-panels" style="--panel-count:' + panels.length + '">' + content +
        '</div><figcaption>' + renderer.renderInline(caption, options, env) + '</figcaption></figure>\n';
    };
    md.core.ruler.before("inline", "case_pdf_page_breaks", (state) => {
      const file = (state.env.filePathRelative ?? "").replaceAll("\\", "/");
      if (file !== "experiment/case3.md" && file !== "experiment/case8.md") return;

      // Pandoc reads the original Markdown. VuePress skips its PDF-only page breaks.
      state.tokens = state.tokens.filter((token) => !(
        token.type === "fence"
        && token.info.trim() === "{=latex}"
        && /^\\Needspace\{[^{}]+\}$/u.test(token.content.trim())
      ));
    });
    md.core.ruler.push("numbered_tables", (state) => {
      const file = state.env.filePathRelative ?? "";
      if (!/^(?:(?:book\/chapter|experiment\/case|appendix\/appendix)\d+|(?:book|experiment|appendix|presentation)\/README)\.md$/u.test(file.replaceAll("\\", "/"))) return;

      let number = 0;
      for (let index = 0; index < state.tokens.length; index++) {
        if (state.tokens[index].type !== "table_open") continue;

        const title = state.tokens[index - 2];
        const children = title?.children?.filter((token) => token.type !== "text" || token.content);
        let captionContent = [];
        if (state.tokens[index - 3]?.type === "paragraph_open"
          && state.tokens[index - 1]?.type === "paragraph_close"
          && children?.[0]?.type === "strong_open"
          && children.at(-1)?.type === "strong_close"
          && /^表\d+　/u.test(children[1]?.content ?? "")) {
          captionContent = children.slice(1, -1);
          captionContent[0].content = captionContent[0].content.replace(/^表\d+　/u, "");
          state.tokens.splice(index - 3, 3);
          index -= 3;
        }

        const captionOpen = new state.Token("caption_open", "caption", 1);
        captionOpen.attrSet("class", "textbook-table-caption");
        const label = new state.Token("text", "", 0);
        label.content = `表${++number}${captionContent.length ? "　" : ""}`;
        const caption = new state.Token("inline", "", 0);
        caption.children = [label, ...captionContent];
        state.tokens.splice(index + 1, 0, captionOpen, caption, new state.Token("caption_close", "caption", -1));
        if (file.replaceAll("\\", "/") === "experiment/case3.md"
          && captionContent[0]?.content === "8T 与 20T 原生 OM 实测对照") {
          state.tokens[index].attrJoin("class", "case3-native-benchmark");
          let groupCell: typeof captionOpen | undefined;
          let groupSize = 0;
          for (let row = index + 4; state.tokens[row].type !== "table_close"; row++) {
            const rowToken = state.tokens[row];
            const [cell, content, end] = state.tokens.slice(row + 1, row + 4);
            if (rowToken.type !== "tr_open" || cell?.type !== "td_open") continue;

            if (!content.content.trim() && end?.type === "td_close" && groupCell) {
              groupCell.attrSet("rowspan", String(++groupSize));
              state.tokens.splice(row + 1, 3);
            } else {
              if (groupCell) rowToken.attrJoin("class", "case3-benchmark-group-start");
              cell.attrJoin("class", "case3-benchmark-chain");
              groupCell = cell;
              groupSize = 1;
            }
          }
        }
        index += 3;
      }
    });
    md.core.ruler.push("numbered_figures", (state) => {
      const file = state.env.filePathRelative ?? "";
      if (!/^(book|experiment|appendix)[/\\]/.test(file)) return;

      // 将图片或 Mermaid 后的手写图题移入对应的 figure。
      const takeCaption = (start: number) => {
        const [open, inline, close] = state.tokens.slice(start, start + 3);
        const children = inline?.children?.filter((token) => token.type !== "text" || token.content);
        if (open?.type !== "paragraph_open" || close?.type !== "paragraph_close"
          || children?.[0]?.type !== "em_open" || children.at(-1)?.type !== "em_close"
          || !/^图\d+　/u.test(children[1]?.content ?? "")) return [];

        const caption = children.slice(1, -1);
        caption[0].content = caption[0].content.replace(/^图\d+　/u, "");
        state.tokens.splice(start, 3);
        return caption;
      };

      let number = 0;
      for (let index = 0; index < state.tokens.length; index++) {
        const inline = state.tokens[index];
        if (inline.type === "fence" && /^mermaid(?:\s|$)/.test(inline.info.trim())) {
          const captionContent = takeCaption(index + 1);
          if (!captionContent.length) {
            const title = new state.Token("text", "", 0);
            title.content = inline.content.match(/^\s*accTitle:\s*(.+)$/m)?.[1]?.trim() ?? "";
            captionContent.push(title);
          }
          const label = new state.Token("text", "", 0);
          label.content = `图${++number}　`;
          const caption = new state.Token("inline", "", 0);
          caption.children = [label, ...captionContent];
          state.tokens.splice(index, 1,
            new state.Token("figure_open", "figure", 1),
            inline,
            new state.Token("figcaption_open", "figcaption", 1),
            caption,
            new state.Token("figcaption_close", "figcaption", -1),
            new state.Token("figure_close", "figure", -1),
          );
          index += 5;
          continue;
        }
        if (inline.type !== "inline" || inline.children?.[0]?.type !== "image") continue;

        const children = inline.children;
        const open = state.tokens[index - 1];
        const close = state.tokens[index + 1];
        if (open?.type === "paragraph_open" && close?.type === "paragraph_close"
          && children[0].attrGet("class")?.split(/\s+/).includes("figure-group")
          && children.every(token => token.type === "image" || token.type === "softbreak"
            || (token.type === "text" && !token.content.trim()))) {
          const group = new state.Token("textbook_figure_group", "figure", 0);
          const label = new state.Token("text", "", 0);
          label.content = '图' + (++number) + '　';
          group.meta = {
            panels: children.filter(token => token.type === "image"),
            caption: [label, ...takeCaption(index + 2)],
            detail: children[0].attrGet("class")?.split(/\s+/).includes("figure-detail"),
          };
          state.tokens.splice(index - 1, 3, group);
          index--;
          continue;
        }
        const standaloneImage = open?.type === "paragraph_open" && close?.type === "paragraph_close"
          && children.length === 1;
        if (!standaloneImage && open?.type !== "figure_open") continue;

        // HTML image dimensions use pixels. Keep print units as CSS lengths on the web.
        const image = children[0];
        const width = image.attrGet("width");
        if (width && /^\d+(?:\.\d+)?mm$/u.test(width)) {
          image.attrs?.splice(image.attrIndex("width"), 1);
          image.attrJoin("class", "textbook-print-width");
          const style = image.attrGet("style");
          image.attrSet("style", `${style ? `${style}; ` : ""}--textbook-figure-width: ${width}`);
        }

        const themeCaption = children.findIndex((token) => token.type === "figcaption_open");
        const numberedTitle = new state.Token("text", "", 0);
        numberedTitle.content = `图${++number}　`;
        let captionContent = takeCaption(index + 2);
        if (!captionContent.length && themeCaption >= 0) {
          captionContent = children.slice(themeCaption + 1, children.findIndex((token) => token.type === "figcaption_close"));
        }
        if (!captionContent.length) {
          const title = new state.Token("text", "", 0);
          title.content = children[0].content;
          captionContent = [title];
        }

        open.type = "figure_open";
        open.tag = "figure";
        open.hidden = false;
        close.type = "figure_close";
        close.tag = "figure";
        close.hidden = false;
        children.splice(
          themeCaption < 0 ? children.length : themeCaption,
          children.length,
          new state.Token("figcaption_open", "figcaption", 1),
          numberedTitle,
          ...captionContent,
          new state.Token("figcaption_close", "figcaption", -1),
        );
      }
    });
  },
});

