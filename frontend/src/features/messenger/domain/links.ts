/** `at` — где кусок начинается в тексте: по нему одинаковые ссылки различаются. */
export type TextPart = { at: number; text: string; href?: string };

const LINK = /\b(?:https?:\/\/|www\.)[^\s<>"«»]+/gi;
// Точка или скобка после ссылки — это уже предложение, а не адрес.
const TAIL = /[.,!?:;)\]}'…]+$/;

/** Разбить текст на обычные куски и ссылки. Ссылкой становятся только http и https. */
export function splitLinks(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let from = 0;
  for (const match of text.matchAll(LINK)) {
    let shown = match[0];
    const tail = TAIL.exec(shown)?.[0] ?? "";
    // Закрывающая скобка остаётся в адресе, если в нём есть открывающая: так пишет Википедия.
    if (tail && !(tail.startsWith(")") && shown.includes("("))) shown = shown.slice(0, -tail.length);
    const href = /^www\./i.test(shown) ? `https://${shown}` : shown;
    if (!URL.canParse(href)) continue;
    if (match.index > from) parts.push({ at: from, text: text.slice(from, match.index) });
    parts.push({ at: match.index, text: shown, href });
    from = match.index + shown.length;
  }
  if (from < text.length) parts.push({ at: from, text: text.slice(from) });
  return parts;
}
