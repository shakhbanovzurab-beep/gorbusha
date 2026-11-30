"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { Download, Loader2, Network } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { SqlResult, SqlRow } from "@/features/prices/domain/sql";
import { sqlErrorMessage } from "@/features/prices/domain/sql";
import { runCatalogQuery } from "@/features/products/model/query-api";
import { onAgentClientAction, type AgentSqlResult } from "@/lib/agent-client-actions";
import { lazyComponent } from "@/lib/lazy-component";
import { Link } from "@/lib/navigation";

import { integer, money, shortDate } from "./format";
import { SqlExportDialog } from "./sql-export-dialog";
import { SqlTableMenu } from "./sql-table-menu";

const SqlEditor = lazyComponent(() => import("./sql-editor").then((module) => ({ default: module.SqlEditor })), {
  loading: () => <div className="h-52 animate-pulse rounded-lg border bg-muted/30" />,
});

const EXAMPLES = [
  "SELECT name, brand, best_price, best_supplier\nFROM products\nWHERE best_price < 50000\nORDER BY best_price\nLIMIT 20",
  "SELECT v.name AS supplier, count(*) AS offers, min(o.price) AS cheapest\nFROM product_offers o\nJOIN vendors v ON v.id = o.vendor_id\nGROUP BY v.name\nORDER BY cheapest",
  "SELECT file_name, kind, status, items_count, uploaded_at\nFROM price_lists\nORDER BY uploaded_at DESC",
  "SELECT p.name, o.price, o.stock, v.name AS supplier\nFROM product_offers o\nJOIN catalog_products p ON p.id = o.product_id\nJOIN vendors v ON v.id = o.vendor_id\nWHERE o.price < 20000\nORDER BY o.price\nLIMIT 30",
];

const DEFAULT_QUERY = EXAMPLES[0];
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

function resultOf(answer: AgentSqlResult): SqlResult {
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

/** The PostgreSQL-flavoured console over the catalogue; the server parses and runs the statement. */
export function SqlTab() {
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [result, setResult] = useState<SqlResult | null>(null);
  const [running, setRunning] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);

  // Снимок результата неизменен между запросами, поэтому строкам хватает позиции в этом снимке.
  const resultRows = useMemo(() => (result?.rows ?? []).map((row, position) => ({ id: `${position}`, row })), [result]);

  const runText = useCallback((sql: string) => {
    setRunning(true);
    void runCatalogQuery(sql)
      .then((answer) => setResult(answer))
      .catch((error: unknown) => setResult({ columns: [], rows: [], error: String(error), ms: 0 }))
      .finally(() => setRunning(false));
  }, []);

  const run = () => runText(query);

  useEffect(
    () =>
      onAgentClientAction((action) => {
        const sql = action.sql;
        if (!sql) return;
        if (sql.action === "clear") {
          setQuery("");
          setResult(null);
          return;
        }
        if (sql.action === "append") {
          setQuery((current) => (current ? `${current}\n${sql.sql}` : sql.sql));
          return;
        }
        setQuery(sql.sql);
        if (sql.action === "run") {
          if (sql.result) {
            setResult(resultOf(sql.result));
            setRunning(false);
          } else runText(sql.sql);
        }
      }),
    [runText],
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <SqlEditor
          value={query}
          onChange={setQuery}
          onRun={run}
          action={
            <div className="flex items-center gap-1.5">
              <SqlTableMenu onPick={(table) => setQuery(`SELECT * FROM ${table}\nLIMIT 20`)} />
              <Button asChild variant="outline" size="xs">
                <Link href="/app/schema" target="_blank" rel="noreferrer">
                  <Network />
                  ER-диаграмма
                </Link>
              </Button>
            </div>
          }
        />
        <div className="flex flex-wrap items-center gap-2">
          {EXAMPLES.map((example, index) => (
            <button
              key={example}
              type="button"
              onClick={() => setQuery(example)}
              className="rounded-md border bg-background px-2 py-1 text-muted-foreground text-xs hover:text-foreground"
            >
              Пример {index + 1}
            </button>
          ))}
        </div>
      </div>

      {running ? (
        <div className="flex items-center gap-2 rounded-xl border bg-card p-4 text-muted-foreground text-sm">
          <Loader2 className="size-4 animate-spin" />
          Выполняем запрос…
        </div>
      ) : null}

      {!running && result ? (
        <QueryResult result={result} resultRows={resultRows} onExport={() => setExportOpen(true)} />
      ) : null}

      {result && !result.error ? (
        <SqlExportDialog open={exportOpen} onOpenChange={setExportOpen} columns={result.columns} rows={result.rows} />
      ) : null}
    </div>
  );
}

function SqlCell({ column, value }: { column: string; value: string | number | null }) {
  if (value === null) return <span className="text-muted-foreground">null</span>;
  if (column === "best_price" || column === "sale_price" || column === "margin")
    return <span className="whitespace-nowrap tabular-nums">{money(Number(value))}</span>;
  if (column === "updated_at") return <span className="whitespace-nowrap">{shortDate(String(value))}</span>;
  if (typeof value === "number") return <span className="tabular-nums">{integer(value)}</span>;
  return <span className="whitespace-nowrap">{String(value)}</span>;
}

function QueryResult({
  result,
  resultRows,
  onExport,
}: {
  result: SqlResult;
  resultRows: { id: string; row: Record<string, string | number | null> }[];
  onExport: () => void;
}) {
  if (result.error) {
    return (
      <div className="rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-destructive text-sm">
        {sqlErrorMessage(result.error)}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-3">
        <p className="text-muted-foreground text-xs">
          {integer(result.rows.length)} строк · {result.ms} мс
        </p>
        <Button type="button" variant="outline" size="sm" onClick={onExport}>
          <Download />
          Экспорт
        </Button>
      </div>
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/40">
              <TableHead className="w-10 px-3 text-end">#</TableHead>
              {result.columns.map((column) => (
                <TableHead key={column} className="px-3 font-mono text-xs">
                  {column}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {resultRows.map(({ id, row }, index) => (
              <TableRow key={id}>
                <TableCell className="w-10 px-3 text-end text-muted-foreground text-xs tabular-nums">
                  {index + 1}
                </TableCell>
                {result.columns.map((column) => (
                  <TableCell key={column} className="px-3">
                    <SqlCell column={column} value={row[column] ?? null} />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
