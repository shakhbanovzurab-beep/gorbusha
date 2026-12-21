/**
 * Числовые фрагменты текста, которые режим стримера размывает: суммы с разделителями разрядов и валютой,
 * проценты со знаком, даты, время, номера заказов и идентификаторы с цифрами. Цифры любой письменности
 * (`\p{Nd}`): у кабинета 16 языков, среди них арабский и хинди. Слова без цифр остаются читаемыми.
 */

// Знак и валюта впереди, затем цифры с разделителями внутри числа (пробелы, неразрывные пробелы, точки,
// запятые, двоеточия, дроби, дефисы дат, апострофы), затем процент или знак валюты.
const NUMBER_FRAGMENT =
  /[+\-\u2212±]?[$€£¥₽]?\p{Nd}(?:[\p{Nd}\u00a0\u202f\u2009 .,:/'’\-–]*\p{Nd})?(?:[\u00a0\u202f ]?[%‰‱₽$€£¥₸₴₺₹₩₫฿])?/gu;

// Слово из букв, цифр и дефисов; если в нём есть цифра (ORD-2024-0042, a1b2c3), оно размывается целиком.
const WORD = /[\p{L}\p{Nd}_](?:[\p{L}\p{Nd}_-]*[\p{L}\p{Nd}_])?/gu;

/** Отрезок `[start, end)` строки, который нужно скрыть. */
export type TextSpan = readonly [start: number, end: number];

const HAS_DIGIT = /\p{Nd}/u;

/** Есть ли в строке что скрывать: быстрая проверка до поиска отрезков. */
export function hasSensitiveText(text: string): boolean {
  return HAS_DIGIT.test(text);
}

function spansOf(pattern: RegExp, text: string): TextSpan[] {
  const spans: TextSpan[] = [];
  pattern.lastIndex = 0;
  for (let match = pattern.exec(text); match !== null; match = pattern.exec(text)) {
    spans.push([match.index, match.index + match[0].length]);
  }
  return spans;
}

/** Отрезки строки с числовыми данными, отсортированные и без пересечений. */
export function sensitiveSpans(text: string): TextSpan[] {
  if (!hasSensitiveText(text)) return [];
  const words = spansOf(WORD, text).filter(([start, end]) => HAS_DIGIT.test(text.slice(start, end)));
  const all = [...spansOf(NUMBER_FRAGMENT, text), ...words].sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const [start, end] of all) {
    const last = merged.at(-1);
    if (last && start <= last[1]) last[1] = Math.max(last[1], end);
    else merged.push([start, end]);
  }
  return merged;
}

/** Строка с цифрами, заменёнными на точки: так её копируют и озвучивают в режиме стримера. */
export function maskDigits(text: string): string {
  return text.replace(/\p{Nd}/gu, "•");
}
