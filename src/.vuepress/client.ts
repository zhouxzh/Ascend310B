import { defineClientConfig, onContentUpdated } from "vuepress/client";
import CourseHome from "./components/CourseHome.vue";

const presentationHtmlPath =
  /\/presentation\/(?:\d{2}-|legacy-\d{2}-)[^/]+\.html$/u;

export default defineClientConfig({
  setup() {
    // Keep cached pages current across New Year, even before the next build.
    onContentUpdated(() => {
      const year = document.querySelector("[data-book-year]");
      if (year) year.textContent = new Intl.DateTimeFormat("en", {
        timeZone: "Asia/Shanghai", year: "numeric",
      }).format(new Date());
    });
  },
  enhance({ app }) {
    app.component("CourseHome", CourseHome);
    if (typeof window === "undefined") return;

    window.addEventListener(
      "click",
      (event) => {
        if (
          event.defaultPrevented ||
          event.button !== 0 ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        ) {
          return;
        }

        const target = event.target;
        if (!(target instanceof Element)) return;

        const anchor = target.closest<HTMLAnchorElement>("a[href]");
        if (
          !anchor ||
          anchor.origin !== window.location.origin ||
          !presentationHtmlPath.test(anchor.pathname)
        ) {
          return;
        }

        // Marp decks are static HTML files in public/, not VuePress routes.
        // Force a document navigation instead of letting Vue Router render 404.
        event.preventDefault();
        event.stopImmediatePropagation();
        window.location.assign(anchor.href);
      },
      true,
    );
  },
});
