import { adminSources } from "./admin-sources";
import { appCommerceSources, storeCommerceSources } from "./commerce-sources";
import { bestHits, withinDeadline } from "./helpers";
import type { GlobalAnswer, GlobalGroup, GlobalHit, GlobalSource } from "./types";
import { workSources } from "./work-sources";

const CACHE_TTL_MS = 30_000;
const cache = new Map<string, { at: number; answer: GlobalAnswer }>();

function sourcesOf(panel: "dashboard" | "store" | "admin"): GlobalSource[] {
  if (panel === "admin") return adminSources();
  if (panel === "store") return [...workSources("store"), ...storeCommerceSources()];
  return [...workSources("dashboard"), ...appCommerceSources()];
}

async function askSource(source: GlobalSource, query: string): Promise<GlobalHit[]> {
  return withinDeadline(source.search(query));
}

/**
 * Fans the query out to every section of the panel in parallel. One slow or broken section
 * never hides the others; the same query is answered from a short cache while the person edits.
 */
export async function searchEverything(
  panel: "dashboard" | "store" | "admin",
  rawQuery: string,
): Promise<GlobalAnswer> {
  const query = rawQuery.trim();
  if (query.length < 2) return { groups: [], failed: 0, total: 0 };
  const key = `${panel}\u0000${query.toLocaleLowerCase()}`;
  const cached = cache.get(key);
  if (cached !== undefined && Date.now() - cached.at < CACHE_TTL_MS) return cached.answer;

  const sources = sourcesOf(panel);
  const settled = await Promise.allSettled(sources.map((source) => askSource(source, query)));
  const groups: GlobalGroup[] = [];
  let failed = 0;
  settled.forEach((result, index) => {
    const source = sources[index];
    if (result.status === "rejected" || source === undefined) {
      failed += 1;
      return;
    }
    const hits = bestHits(result.value, query);
    if (hits.length > 0) groups.push({ source: source.id, hits });
  });

  const answer = { groups, failed, total: sources.length };
  cache.set(key, { at: Date.now(), answer });
  if (cache.size > 40) cache.delete(cache.keys().next().value as string);
  return answer;
}
