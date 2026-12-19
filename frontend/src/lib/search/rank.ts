/** Ранжирование списка поисковым запросом без повторного счёта в компараторе. */

import { type SearchField, searchScore } from "./match";

export function rankBySearch<T>(
  rows: readonly T[],
  query: string,
  fields: (row: T) => readonly SearchField[],
  compare?: (left: T, right: T) => number,
): T[] {
  const needle = query.trim();
  if (!needle) return compare ? rows.toSorted(compare) : [...rows];
  const scored = rows.map((row) => ({ row, score: searchScore(needle, fields(row)) }));
  scored.sort((left, right) => right.score - left.score || (compare ? compare(left.row, right.row) : 0));
  return scored.map((entry) => entry.row);
}
