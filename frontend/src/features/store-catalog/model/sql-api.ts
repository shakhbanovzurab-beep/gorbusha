import type { SqlResult, SqlRow } from "@/features/prices/domain/sql";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

const NUMERIC_COLUMNS = new Set(["price", "sale_price", "stock", "offers_count", "supplier_count"]);

function cellValue(column: string, value: unknown): string | number | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "number") return value;
  if (typeof value === "boolean") return value ? "true" : "false";
  if (NUMERIC_COLUMNS.has(column)) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return String(value);
}

/** The store's read-only SQL over the market views and the public supplier directory. */
export async function runStoreQuery(sql: string): Promise<SqlResult> {
  const answer = await dataOf(apiClient.POST("/v1/store/query", { body: { sql } }));
  return {
    columns: answer.columns,
    rows: answer.rows.map(
      (values) =>
        Object.fromEntries(answer.columns.map((column, index) => [column, cellValue(column, values[index])])) as SqlRow,
    ),
    error: answer.error,
    ms: answer.duration_ms,
  };
}
