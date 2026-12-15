import { textDocumentHtml } from "./html-frame";
import type { MailDetail, MailDraftBody } from "./types";

export type ComposeMode = MailDraftBody["mode"];

const RE = /^\s*re\s*:/i;
const FWD = /^\s*fwd?\s*:/i;

export function emptyDraft(): MailDraftBody {
  return { mode: "new", source_message_id: null, to: [], cc: [], bcc: [], subject: "", html: "", text: "" };
}

/** Строка над цитатой: «12 дек. 2026 г., 10:05, Анна <anna@…>:» — на языке интерфейса. */
export type QuoteHeader = (message: MailDetail) => string;

function quoted(message: MailDetail, header: QuoteHeader): string {
  const body = message.html ?? textDocumentHtml(message.body_text);
  const line = header(message).replaceAll("&", "&amp;").replaceAll("<", "&lt;");
  return `${QUOTE_OPEN}<p>${line}</p><blockquote type="cite">${body}</blockquote></div>`;
}

/** Цитата исходного письма хранится после редактируемой части и не проходит через редактор. */
const QUOTE_OPEN = '<div data-mail-quote="">';

export function splitQuote(html: string): { own: string; quote: string } {
  const at = html.indexOf(QUOTE_OPEN);
  return at < 0 ? { own: html, quote: "" } : { own: html.slice(0, at), quote: html.slice(at) };
}

export function joinQuote(own: string, quote: string): string {
  return own + quote;
}

const lower = (value: string) => value.toLowerCase();

/** Ответ, ответ всем или пересылка письма как новый черновик. `self` — адрес ящика. */
export function draftFor(mode: ComposeMode, message: MailDetail, self: string, header: QuoteHeader): MailDraftBody {
  const subject = message.subject;
  if (mode === "forward") {
    return {
      ...emptyDraft(),
      mode,
      source_message_id: message.id,
      subject: FWD.test(subject) ? subject : `Fwd: ${subject}`,
      html: quoted(message, header),
    };
  }
  const outgoing = lower(message.from_address) === lower(self);
  const to = outgoing ? message.to.map((item) => item.address) : [message.from_address];
  const taken = new Set([lower(self), ...to.map(lower)]);
  const others =
    mode === "reply_all"
      ? [...message.to, ...message.cc].map((item) => item.address).filter((address) => !taken.has(lower(address)))
      : [];
  return {
    ...emptyDraft(),
    mode,
    source_message_id: message.id,
    to,
    cc: [...new Set(others)],
    subject: RE.test(subject) ? subject : `Re: ${subject}`,
    html: quoted(message, header),
  };
}

/** Текст ответа Leo как абзацы HTML для редактора; цитата исходного письма остаётся под ним. */
export function paragraphs(text: string): string {
  return text
    .split(/\n{2,}/)
    .map((block) => block.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll("\n", "<br>"))
    .map((block) => `<p>${block}</p>`)
    .join("");
}
