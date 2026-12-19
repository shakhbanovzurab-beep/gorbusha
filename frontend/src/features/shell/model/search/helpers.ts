import { searchScore } from "@/lib/search/match";

import type { GlobalHit } from "./types";

/** The result count one source may add; the whole palette stays scannable. */
export const HITS_PER_SOURCE = 5;
/** A source asks for a wider pool so the strongest matches survive ranking. */
export const CANDIDATE_HITS = HITS_PER_SOURCE * 4;
/** A slow section must not hold the whole palette. */
const SOURCE_TIMEOUT_MS = 3_500;

/**
 * Exact title, then a prefix, then a word start, then any substring, then a subtitle match;
 * Russian and Latin spellings rank as equal names. A newer match wins equal titles.
 */
export function relevance(hit: GlobalHit, query: string): number {
  const score = searchScore(query, [hit.title, hit.subtitle, hit.snippet], [12, 5, 2]);
  const at = hit.at === undefined ? 0 : Date.parse(hit.at) || 0;
  return Math.max(score, 1) * 1e13 + at;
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
