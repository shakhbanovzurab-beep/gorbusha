import { LANGUAGE_CODES, languageDirection } from "../lib/language";
import { ADMIN_LANGUAGE, APP_LANGUAGE } from "./config";

/**
 * Код до первой отрисовки: язык страницы по правилу resolveLocale, `lang` и `dir` на <html> и предзагрузка
 * каталога этого языка, чтобы он скачивался параллельно с кодом приложения.
 */
export function languageBootScript(catalogueUrls: Readonly<Record<string, string>>): string {
  const directions = Object.fromEntries(LANGUAGE_CODES.map((code) => [code, languageDirection(code)]));
  return `
    (function () {
      var root = document.documentElement;
      var path = window.location.pathname;
      var language = ${JSON.stringify(APP_LANGUAGE)};
      if (path === "/admin" || path.indexOf("/admin/") === 0) {
        language = ${JSON.stringify(ADMIN_LANGUAGE)};
      }
      root.lang = language;
      root.dir = ${JSON.stringify(directions)}[language];
      var url = ${JSON.stringify(catalogueUrls)}[language];
      if (url) {
        var link = document.createElement("link");
        link.rel = "preload";
        link.as = "fetch";
        link.href = url;
        link.crossOrigin = "anonymous";
        document.head.appendChild(link);
      }
    })();
  `;
}
