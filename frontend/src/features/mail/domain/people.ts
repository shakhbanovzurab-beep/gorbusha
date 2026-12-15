/** Имена, адреса и инициалы: эмодзи и составные символы считаются целиком (Intl.Segmenter). */

const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });

/** Первая видимая буква или эмодзи имени — не половина суррогатной пары. */
export function initialOf(name: string, address: string): string {
  const source = (name || address).trim();
  const first = segmenter.segment(source)[Symbol.iterator]().next();
  return first.done ? "?" : first.value.segment.toLocaleUpperCase();
}

/** Имя для списка: имя отправителя или адрес до «@». */
export function displayName(name: string, address: string): string {
  return name.trim() || address.split("@")[0] || address;
}

const ADDRESS = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Адреса из того, что человек ввёл через запятую, точку с запятой или пробел; «Имя <адрес>» тоже. */
export function parseAddresses(value: string): { valid: string[]; invalid: string[] } {
  const valid: string[] = [];
  const invalid: string[] = [];
  for (const raw of value.split(/[,;\n]+/)) {
    const part = raw.trim();
    if (!part) continue;
    const inside = /<([^>]+)>/.exec(part)?.[1]?.trim() ?? part;
    if (ADDRESS.test(inside)) valid.push(inside.toLowerCase());
    else invalid.push(part);
  }
  return { valid: [...new Set(valid)], invalid };
}

/** Тона аватаров: имя всегда получает один и тот же цвет из палитры темы. */
const TONES = ["bg-chart-1", "bg-chart-2", "bg-chart-3", "bg-chart-4", "bg-chart-5"] as const;

export function toneOf(address: string): (typeof TONES)[number] {
  let hash = 0;
  for (const char of address) hash = (hash * 31 + (char.codePointAt(0) ?? 0)) >>> 0;
  return TONES[hash % TONES.length] ?? TONES[0];
}
