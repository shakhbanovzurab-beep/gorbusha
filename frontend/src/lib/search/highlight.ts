/** Подсветка найденных слов в результате, включая транслитерацию и «ё». */

import { searchTerms, searchVariants } from "./translit";

const escapeRegex = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function withYo(value: string): string[] {
  if (!value.includes("е")) return [value];
  return [...new Set([value, value.replace("е", "ё"), value.replaceAll("е", "ё")])];
}

/** Шаблон для подсветки слов запроса в любом их написании; null — запрос пустой. */
export function highlightPattern(query: string): RegExp | null {
  const variants = new Set<string>();
  for (const term of searchTerms(query)) {
    for (const variant of searchVariants(term)) {
      for (const written of withYo(variant)) if (written) variants.add(written);
    }
  }
  const parts = [...variants].toSorted((left, right) => right.length - left.length).map(escapeRegex);
  if (parts.length === 0) return null;
  return new RegExp(`(${parts.join("|")})`, "giu");
}
