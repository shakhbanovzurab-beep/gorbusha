/** Релевантное сравнение поискового запроса с полями результата. */

import { normalizeSearchText, searchTerms, searchVariants, tokenizeSearch } from "./translit";

export type SearchField = string | null | undefined;

type PreparedField = {
  readonly normalized: string;
  readonly words: readonly string[];
  readonly symbols: ReadonlySet<string>;
};

const EXACT = 100;
const PREFIX = 80;
const SUBSTRING = 60;
const FIELD_SUBSTRING = 55;
const FUZZY = 30;
const EXACT_PHRASE = 40;
const PREFIX_PHRASE = 20;
const WORD_PHRASE = 10;
const INSIDE_PHRASE = 5;

const fieldCache = new Map<string, PreparedField>();

function prepareField(text: string): PreparedField {
  const cached = fieldCache.get(text);
  if (cached) return cached;
  const normalized = normalizeSearchText(text);
  const prepared = {
    normalized,
    words: tokenizeSearch(text),
    symbols: new Set([...normalized].filter((char) => !/[\p{L}\p{N}]/u.test(char))),
  };
  if (fieldCache.size > 2048) fieldCache.delete(fieldCache.keys().next().value as string);
  fieldCache.set(text, prepared);
  return prepared;
}

function distanceWithin(left: string, right: string, limit: number): boolean {
  if (Math.abs(left.length - right.length) > limit) return false;
  let previousPrevious: number[] | null = null;
  let previous = Array.from({ length: right.length + 1 }, (_, index) => index);
  for (let index = 1; index <= left.length; index += 1) {
    const char = left[index - 1] as string;
    const current = [index];
    for (let offset = 1; offset <= right.length; offset += 1) {
      const other = right[offset - 1] as string;
      let value = Math.min(
        (previous[offset] ?? 0) + 1,
        (current[offset - 1] ?? 0) + 1,
        (previous[offset - 1] ?? 0) + (char === other ? 0 : 1),
      );
      if (
        previousPrevious !== null &&
        index > 1 &&
        offset > 1 &&
        char === right[offset - 2] &&
        left[index - 2] === other
      ) {
        value = Math.min(value, (previousPrevious[offset - 2] ?? 0) + 1);
      }
      current.push(value);
    }
    previousPrevious = previous;
    previous = current;
  }
  return (previous[right.length] ?? 0) <= limit;
}

function fuzzyScore(variant: string, words: readonly string[]): number {
  if (variant.length < 5 || /^\d+$/.test(variant)) return 0;
  const limit = variant.length < 8 ? 1 : 2;
  for (const word of words) {
    if (Math.abs(word.length - variant.length) > limit || !/^\p{L}+$/u.test(word)) continue;
    if (distanceWithin(variant, word, limit)) return limit === 1 ? FUZZY : FUZZY - 5;
  }
  return 0;
}

function termFieldScore(term: string, field: PreparedField): number {
  let best = 0;
  for (const variant of searchVariants(term)) {
    for (const word of field.words) {
      if (word === variant) return EXACT;
      if (variant.length >= 2) {
        if (word.startsWith(variant)) best = Math.max(best, PREFIX);
        else if (word.includes(variant)) best = Math.max(best, SUBSTRING);
      }
    }
    if (variant.length < 2 && !/^[\p{L}\p{N}]$/u.test(variant) && field.symbols.has(variant))
      best = Math.max(best, FIELD_SUBSTRING);
    if (best < FUZZY) best = Math.max(best, fuzzyScore(variant, field.words));
  }
  return best;
}

function phraseForms(query: string, terms: readonly string[]): string[] {
  const forms = new Set([normalizeSearchText(tokenizeSearch(query).join(" ")), terms.join(" ")]);
  if (terms.length === 1) for (const variant of searchVariants(terms[0] as string)) forms.add(variant);
  forms.delete("");
  return [...forms];
}

function phraseBonus(normalized: string, forms: readonly string[]): number {
  let best = forms.some((form) => normalized.includes(form)) ? INSIDE_PHRASE : 0;
  for (const phrase of forms) {
    if (normalized === phrase) return EXACT_PHRASE;
    if (normalized.startsWith(phrase)) best = Math.max(best, PREFIX_PHRASE);
    else if (` ${normalized}`.includes(` ${phrase}`)) best = Math.max(best, WORD_PHRASE);
  }
  return best;
}

function weightAt(index: number, weights: readonly number[] | undefined): number {
  if (weights !== undefined && index < weights.length) return weights[index] as number;
  if (index === 0) return 10;
  return index === 1 ? 6 : 4;
}

/**
 * Насколько поля отвечают запросу: 0 — не совпало, пустой запрос совпадает спокойно.
 * Все слова запроса обязательны, каждое ищется в любом написании и в любом поле.
 */
export function searchScore(query: string, fields: readonly SearchField[], weights?: readonly number[]): number {
  const terms = searchTerms(query);
  if (terms.length === 0) return 1;
  const prepared: { field: PreparedField; weight: number }[] = [];
  fields.forEach((field, index) => {
    if (!field) return;
    prepared.push({ field: prepareField(field), weight: weightAt(index, weights) });
  });
  if (prepared.length === 0) return 0;
  let total = 0;
  for (const term of terms) {
    let best = 0;
    for (const { field, weight } of prepared) {
      const score = termFieldScore(term, field);
      if (score > 0) best = Math.max(best, score * weight);
    }
    if (best === 0) return 0;
    total += best;
  }
  const forms = phraseForms(query, terms);
  let bonus = 0;
  for (const { field, weight } of prepared) {
    bonus = Math.max(bonus, phraseBonus(field.normalized, forms) * weight);
  }
  return total + bonus;
}

/** Совпадает ли запрос с полями; пустой запрос подходит ко всему. */
export function matchesSearch(query: string, fields: readonly SearchField[], weights?: readonly number[]): boolean {
  return searchScore(query, fields, weights) > 0;
}
