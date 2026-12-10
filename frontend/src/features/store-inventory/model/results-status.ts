export type ResultsStatus = "pending" | "error" | "empty" | "ready";

/** What the list area shows: loading, an error with retry, an empty state, or the table. */
export function resultsStatus(query: { isPending: boolean; isError: boolean }, count: number): ResultsStatus {
  if (query.isPending) return "pending";
  if (query.isError) return "error";
  return count === 0 ? "empty" : "ready";
}
