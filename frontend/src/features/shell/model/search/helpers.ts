import type { GlobalHit } from "./types";

/** The result count one source may add; the whole palette stays scannable. */
export const HITS_PER_SOURCE = 5;
/** A slow section must not hold the whole palette. */
const SOURCE_TIMEOUT_MS = 3_500;

const normal = (text: string) => text.trim().toLocaleLowerCase();

/** Exact title, then a prefix, then a word start, then any substring, then a subtitle match. */
export function relevance(hit: GlobalHit, query: string): number {
  const needle = normal(query);
  if (!needle) return 0;
  const title = normal(hit.title);
  let score = 0;
  if (title === needle) score = 100;
  else if (title.startsWith(needle)) score = 80;
  else if (` ${title}`.includes(` ${needle}`)) score = 60;
  else if (title.includes(needle)) score = 40;
  else if (normal(hit.subtitle ?? "").includes(needle)) score = 30;
  else if (normal(hit.snippet ?? "").includes(needle)) score = 20;
  else score = 10;
  const at = hit.at === undefined ? 0 : Date.parse(hit.at) || 0;
  return score * 1e13 + at;
}

/** Orders the matches of one source and keeps the strongest. */
export function bestHits(hits: GlobalHit[], query: string): GlobalHit[] {
  return [...hits].sort((left, right) => relevance(right, query) - relevance(left, query)).slice(0, HITS_PER_SOURCE);
}

/** A rejected or hanging source does not take the rest of the palette with it. */
export async function withinDeadline<T>(work: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      work,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error("search timeout")), SOURCE_TIMEOUT_MS);
      }),
    ]);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
  }
}
