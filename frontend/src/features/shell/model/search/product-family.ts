import { normalizeSearchText, tokenizeSearch } from "@/lib/search/translit";

/** A product's model family: the brand prefix and the first two name words after it. */
export function productFamily(name: string, brand: string): string {
  const brandWords = new Set(tokenizeSearch(brand));
  const words = tokenizeSearch(name);
  let start = 0;
  while (start < words.length && brandWords.has(words[start] as string)) start += 1;
  const core = words.slice(start, start + 2);
  return core.length > 0 ? core.join(" ") : normalizeSearchText(name).trim();
}
