/** Нормализация, слова и варианты написания для общего поиска по платформе. */

import { CYR_TO_LAT, LAT_DIGRAPHS, LAT_TO_CYR, RUSSIAN_ENDINGS, VOWELS } from "./alphabet";
import { ALIAS_FORMS, ALIASES, SYNONYM_INDEX } from "./lexicon";

const MAX_TERMS = 8;
const MAX_VARIANTS = 40;
const WORD = /[\p{L}\p{N}]+/gu;
const BOUNDARY = /(?<=\p{N})(?=\p{L})|(?<=\p{L})(?=\p{N})/u;
const CYRILLIC = /[а-я]/;
const LATIN = /[a-z]/;

const termCache = new Map<string, readonly string[]>();
const variantCache = new Map<string, readonly string[]>();

export function normalizeSearchText(value: string): string {
  return value.normalize("NFKC").toLocaleLowerCase().replaceAll("ё", "е");
}

export function tokenizeSearch(value: string): string[] {
  const found: string[] = [];
  for (const raw of normalizeSearchText(value).match(WORD) ?? []) {
    for (const part of raw.split(BOUNDARY)) if (part) found.push(part);
  }
  return found;
}

export function canonicalWord(word: string): string {
  return ALIASES[word] ?? word;
}

export function searchTerms(value: string): readonly string[] {
  const cached = termCache.get(value);
  if (cached) return cached;
  const terms: string[] = [];
  const seen = new Set<string>();
  for (const word of tokenizeSearch(value)) {
    const mapped = canonicalWord(word);
    if (!seen.has(mapped)) {
      seen.add(mapped);
      terms.push(mapped);
    }
  }
  if (terms.length === 0) {
    const fallback = normalizeSearchText(value).trim();
    if (fallback) terms.push(fallback);
  }
  const result = terms.slice(0, MAX_TERMS);
  if (termCache.size > 512) termCache.delete(termCache.keys().next().value as string);
  termCache.set(value, result);
  return result;
}

function stemsOf(word: string): string[] {
  const found: string[] = [];
  if (CYRILLIC.test(word)) {
    for (const ending of RUSSIAN_ENDINGS) {
      if (word.endsWith(ending) && word.length - ending.length >= 3) {
        found.push(word.slice(0, -ending.length));
        break;
      }
    }
  } else if (LATIN.test(word) && word.length >= 4 && word.endsWith("s")) {
    if (!word.endsWith("ss")) found.push(word.slice(0, -1));
    if (word.endsWith("es") && word.length >= 5) found.push(word.slice(0, -2));
  }
  return found;
}

function cyrToLat(word: string): string[] {
  const candidates = [word];
  if (word.startsWith("ай") && word.length > 2) candidates.push(`i${word.slice(2)}`);
  const found: string[] = [];
  for (const candidate of candidates) {
    const value = [...candidate].map((char) => CYR_TO_LAT[char] ?? char).join("");
    if (value && !found.includes(value)) found.push(value);
  }
  return found;
}

function latWord(word: string): string {
  const out: string[] = [];
  let index = 0;
  while (index < word.length) {
    const pair = word.slice(index, index + 2);
    const digraph = LAT_DIGRAPHS[pair];
    if (digraph !== undefined) {
      out.push(digraph);
      index += 2;
      continue;
    }
    const char = word[index] as string;
    if (char === "c") {
      const following = word[index + 1] ?? "";
      out.push("eiy".includes(following) ? "с" : "к");
    } else {
      out.push(LAT_TO_CYR[char] ?? char);
    }
    index += 1;
  }
  return out.join("");
}

function latToCyr(word: string): string[] {
  const base = latWord(word);
  const variants = [base];
  if (word.startsWith("i") && word.length > 1 && !VOWELS.has(word[1] as string)) {
    const prefixed = `ай${latWord(word.slice(1))}`;
    variants.push(prefixed);
    if (prefixed.endsWith("е") && prefixed.length > 4) variants.push(prefixed.slice(0, -1));
  }
  if (base.endsWith("е") && base.length > 4) variants.push(base.slice(0, -1));
  return [...new Set(variants)].filter(Boolean);
}

function addVariant(forms: string[], value: string): void {
  if (value && !forms.includes(value) && forms.length < MAX_VARIANTS) forms.push(value);
}

export function searchVariants(token: string): readonly string[] {
  const cached = variantCache.get(token);
  if (cached) return cached;
  const raw = normalizeSearchText(token);
  const base = canonicalWord(raw);
  const forms: string[] = [];
  addVariant(forms, raw);
  addVariant(forms, base);
  const seeds = [raw, base];
  for (let index = 0; index < seeds.length && index < 4; index += 1) {
    for (const stem of stemsOf(seeds[index] as string)) {
      addVariant(forms, stem);
      seeds.push(stem);
    }
  }
  for (const seed of [...seeds]) {
    if (CYRILLIC.test(seed)) {
      for (const variant of cyrToLat(seed)) addVariant(forms, variant);
    } else if (LATIN.test(seed)) {
      for (const variant of latToCyr(seed)) addVariant(forms, variant);
    }
  }
  for (const form of ALIAS_FORMS[base] ?? []) addVariant(forms, form);
  for (const word of SYNONYM_INDEX.get(base) ?? SYNONYM_INDEX.get(raw) ?? []) addVariant(forms, word);
  const result = forms.slice(0, MAX_VARIANTS);
  if (variantCache.size > 512) variantCache.delete(variantCache.keys().next().value as string);
  variantCache.set(token, result);
  return result;
}
