"use client";

import { useCallback, useMemo, useState } from "react";

import { Download, Loader2, Network } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { SqlResult } from "@/features/prices/domain/sql";
import { sqlErrorMessage } from "@/features/prices/domain/sql";
import { integer, money, shortDate } from "@/features/products/ui/format";
import { SqlExportDialog } from "@/features/products/ui/sql-export-dialog";
import { SqlTableMenu } from "@/features/products/ui/sql-table-menu";
import { lazyComponent } from "@/lib/lazy-component";

import { runStoreQuery } from "../model/sql-api";
import { ErDiagramDialog } from "./er-dialog";

const SqlEditor = lazyComponent(
  () => import("@/features/products/ui/sql-editor").then((module) => ({ default: module.SqlEditor })),
  {
    loading: () => <div className="h-52 animate-pulse rounded-lg border bg-muted/30" />,
  },
);

const EXAMPLES = [
  "SELECT name, brand, sale_price, supplier_name, supplier_count\nFROM market_catalog\nWHERE sale_price < 50000\nORDER BY sale_price\nLIMIT 20",
  "SELECT supplier_name, count(*) AS offers, min(sale_price) AS cheapest\nFROM market_catalog\nGROUP BY supplier_name\nORDER BY cheapest",
  "SELECT name, brand, sale_price, stock, supplier_name\nFROM market_catalog\nWHERE stock > 0\nORDER BY sale_price\nLIMIT 30",
];

const TABLES = [
  { name: "market_catalog" },
  { name: "market_offers" },
  { name: "organizations" },
  { name: "supplier_profiles" },
];

/** The shop's read-only SQL console over the market: the same editor, its own safe tables. */
export function StoreSqlTab() {
  const [query, setQuery] = useState(EXAMPLES[0]);
  const [result, setResult] = useState<SqlResult | null>(null);
  const [running, setRunning] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [erOpen, setErOpen] = useState(false);

  const resultRows = useMemo(() => (result?.rows ?? []).map((row, position) => ({ id: `${position}`, row })), [result]);

  const runText = useCallback((sql: string) => {
    setRunning(true);
    void runStoreQuery(sql)
      .then((answer) => setResult(answer))
      .catch((error: unknown) => setResult({ columns: [], rows: [], error: String(error), ms: 0 }))
      .finally(() => setRunning(false));
  }, []);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <SqlEditor
          value={query}
          onChange={setQuery}
          onRun={() => runText(query)}
          action={
            <>
              <Button type="button" variant="outline" size="xs" onClick={() => setErOpen(true)}>
                <Network />
                ER-диаграмма
              </Button>
              <SqlTableMenu tables={TABLES} onPick={(table) => setQuery(`SELECT * FROM ${table}\nLIMIT 20`)} />
            </>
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

      <ErDiagramDialog open={erOpen} onOpenChange={setErOpen} />
    </div>
  );
}

function SqlCell({ column, value }: { column: string; value: string | number | null }) {
  if (value === null) return <span className="text-muted-foreground">null</span>;
  if (column === "sale_price" || column === "price")
    return <span className="whitespace-nowrap tabular-nums">{money(Number(value))}</span>;
  if (column === "updated_at" || column === "uploaded_at")
    return <span className="whitespace-nowrap">{shortDate(String(value))}</span>;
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
