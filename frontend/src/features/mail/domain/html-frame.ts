/**
 * Документ письма для песочницы. HTML уже очищен сервером; здесь он получает свою CSP (без скриптов, без внешних
 * стилей, картинки — только вложения письма, а внешние — когда человек разрешил), ссылки открываются в новой
 * вкладке, а цитаты клиентов (Gmail, Outlook, Apple Mail, Thunderbird) сворачиваются в <details>.
 */

const QUOTES = [
  "div.gmail_quote",
  "blockquote[type='cite']",
  "div.yahoo_quoted",
  "div.moz-cite-prefix",
  "div#divRplyFwdMsg",
  "div#appendonsend",
  "div#mail-editor-reference-message-container",
].join(",");

export type FrameOptions = {
  /** Внешние картинки разрешены человеком для этого письма. */
  remoteImages: boolean;
  /** Подпись свёрнутой цитаты на языке интерфейса. */
  quoteLabel: string;
  /** Тёмная тема кабинета для текстового письма; HTML-письмо всегда на белом листе, под который свёрстано. */
  dark: boolean;
  /** Белый лист с полями: HTML-письмо в тёмной теме кабинета. */
  paper?: boolean;
  /** Origins of this message's own inline pictures; remote sends never add theirs. */
  inlineOrigins?: readonly string[];
};

const STYLE = `
html,body{margin:0;padding:0}
body{font:14px/1.55 -apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif,"Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji";
color:CanvasText;overflow-wrap:anywhere;word-break:break-word}
img{max-width:100%;height:auto}
table{max-width:100%!important}
pre{white-space:pre-wrap}
a{color:LinkText}
blockquote{margin:0 0 0 .6em;padding-left:.8em;border-left:3px solid color-mix(in srgb,CanvasText 18%,transparent)}
details.mail-quote>summary{cursor:pointer;list-style:none;display:inline-block;padding:0 .5em;border-radius:6px;
background:color-mix(in srgb,CanvasText 8%,transparent);color:color-mix(in srgb,CanvasText 60%,transparent);font-size:12px;user-select:none}
details.mail-quote>summary::-webkit-details-marker{display:none}
details.mail-quote[open]>summary{margin-bottom:.5em}
`;

export function policy(remoteImages: boolean, ownOrigins: readonly string[]): string {
  const images = ["data:", ...ownOrigins, ...(remoteImages ? ["https:", "http:"] : [])].join(" ");
  return `default-src 'none'; img-src ${images}; style-src 'unsafe-inline'; font-src data:; form-action 'none'; base-uri 'none'`;
}

/**
 * Источники картинок самого письма: только те, чьи ссылки сервер выдал для вложений этого письма.
 * Ссылка с подписью чужого хоста не должна расширять CSP: маркер в query-строке подделывает любой отправитель.
 */
export function ownImageOrigins(sources: readonly string[], allowedOrigins: readonly string[]): string[] {
  const allowed = new Set<string>();
  for (const origin of allowedOrigins) {
    try {
      allowed.add(new URL(origin).origin);
    } catch {
      // Некорректный origin сервера не открывает картинки.
    }
  }
  const origins = new Set<string>();
  for (const src of sources) {
    try {
      const origin = new URL(src).origin;
      if (allowed.has(origin)) origins.add(origin);
    } catch {
      // Не URL: такую картинку CSP и так не загрузит.
    }
  }
  return [...origins];
}

function foldQuotes(doc: Document, label: string) {
  for (const quote of doc.querySelectorAll(QUOTES)) {
    if (quote.closest("details.mail-quote")) continue;
    const details = doc.createElement("details");
    details.className = "mail-quote";
    const summary = doc.createElement("summary");
    summary.textContent = label;
    summary.title = label;
    quote.replaceWith(details);
    details.append(summary, quote);
  }
}

/** srcdoc для <iframe sandbox>: очищенный HTML письма с CSP и свёрнутыми цитатами. */
export function frameDocument(html: string, options: FrameOptions): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  foldQuotes(doc, options.quoteLabel);
  for (const link of doc.querySelectorAll("a[href]")) {
    link.setAttribute("target", "_blank");
    link.setAttribute("rel", "noopener noreferrer nofollow");
  }
  const sources = [...doc.querySelectorAll("img[src]")].map((image) => image.getAttribute("src") ?? "");
  const csp = policy(options.remoteImages, ownImageOrigins(sources, options.inlineOrigins ?? []));
  const scheme = options.dark ? "dark" : "light";
  // Схема задаётся явно: иначе рамка берёт тему системы, а не тему кабинета.
  const page = `:root{color-scheme:${scheme}}body{background:${options.dark ? "transparent" : "Canvas"}${options.paper ? ";padding:16px;border-radius:8px" : ""}}`;
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${csp}"><meta name="color-scheme" content="${scheme}"><meta name="referrer" content="no-referrer"><style>${STYLE}${page}</style></head><body>${doc.body.innerHTML}</body></html>`;
}

/** Текст письма без HTML: абзацы и ссылки, безопасно экранированные. */
export function textDocumentHtml(text: string): string {
  const escaped = text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
  const linked = escaped.replace(/https?:\/\/[^\s<]+/g, (url) => `<a href="${url}">${url}</a>`);
  const quoted = linked.replace(/((?:^&gt;.*(?:\n|$))+)/gm, (block) => `<blockquote type="cite">${block}</blockquote>`);
  return `<div style="white-space:pre-wrap">${quoted}</div>`;
}
