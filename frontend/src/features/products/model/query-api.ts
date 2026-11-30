import type { SqlResult, SqlRow } from "@/features/prices/domain/sql";
import type { AgentSqlResult } from "@/lib/agent-client-actions";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

const NUMERIC_COLUMNS = new Set(["best_price", "offers_count", "stock", "markup", "sale_price", "margin"]);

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

export async function runCatalogQuery(sql: string): Promise<SqlResult> {
  const answer = await dataOf(apiClient.POST("/v1/catalog/query", { body: { sql } }));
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


/** The agent's run snapshot as the console's result: the same conversion as a manual run. */
export function resultFromAgent(answer: AgentSqlResult): SqlResult {
  return {
    columns: [...answer.columns],
    rows: answer.rows.map(
      (row) =>
        Object.fromEntries(
          answer.columns.map((column) => [column, cellValue(column, row[column])]),
        ) as SqlRow,
    ),
    error: answer.error,
    ms: answer.ms,
  };
}
