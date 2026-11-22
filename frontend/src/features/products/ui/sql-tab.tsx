"use client";

import { useMemo, useState } from "react";

import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { runSql, SQL_COLUMNS, type SqlResult, type SqlRow } from "@/features/prices/domain/sql";
import { lazyComponent } from "@/lib/lazy-component";

import { CATEGORY_LABELS, integer, money, shortDate } from "./format";
import { SqlExportDialog } from "./sql-export-dialog";

const SqlEditor = lazyComponent(() => import("./sql-editor").then((module) => ({ default: module.SqlEditor })), {
  loading: () => <div className="h-52 animate-pulse rounded-lg border bg-muted/30" />,
});

const COLUMN_LABELS: Record<string, string> = {
  name: "name — название",
  brand: "brand — бренд",
  category: "category — категория",
  best_price: "best_price — закупка",
  best_supplier: "best_supplier — поставщик",
  country: "country — страна",
  offers_count: "offers_count — предложений",
  stock: "stock — остаток",
  markup: "markup — наценка, %",
  sale_price: "sale_price — продажа",
  margin: "margin — маржа",
  updated_at: "updated_at — обновлено",
};

const EXAMPLES = [
  "SELECT name, brand, best_price, best_supplier\nFROM products\nWHERE best_price < 50000\nORDER BY best_price\nLIMIT 20",
  "SELECT name, best_price, sale_price, margin\nFROM products\nWHERE margin < 0",
  "SELECT name, offers_count, stock\nFROM products\nWHERE offers_count > 1\nORDER BY offers_count DESC\nLIMIT 30",
  "SELECT name, category, sale_price\nFROM products\nWHERE category = 'Смартфоны'\nORDER BY sale_price DESC\nLIMIT 15",
];

const DEFAULT_QUERY = EXAMPLES[0];

/** The PostgreSQL-flavoured console over the catalogue: one table, a small SELECT grammar, real results. */
export function SqlTab({ rows }: { rows: CatalogRow[] }) {
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [result, setResult] = useState<SqlResult | null>(null);
  const [exportOpen, setExportOpen] = useState(false);

  // Снимок результата неизменен между запросами, поэтому строкам хватает позиции в этом снимке.
  const resultRows = useMemo(() => (result?.rows ?? []).map((row, position) => ({ id: `${position}`, row })), [result]);

  const source: SqlRow[] = rows.map(({ product, purchase, sale, margin, markupPercent, stock }) => ({
    name: product.name,
    brand: product.brand,
    category: CATEGORY_LABELS[product.category],
    best_price: purchase,
    best_supplier: product.best.supplierName,
    country: product.best.country ?? "",
    offers_count: product.offers.length,
    stock,
    markup: Math.round(markupPercent),
    sale_price: sale,
    margin,
    updated_at: product.updatedAt,
  }));

  const run = () => setResult(runSql(query, source));

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-2 lg:col-span-2">
          <SqlEditor value={query} onChange={setQuery} onRun={run} />
          <div className="flex flex-wrap gap-1.5">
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

        <aside className="flex flex-col gap-2 rounded-xl border bg-card p-4">
          <h3 className="font-medium text-sm">Таблица products</h3>
          <ul className="flex flex-col gap-1 font-mono text-xs">
            {SQL_COLUMNS.map((column) => (
              <li key={column} className="flex items-center justify-between gap-2">
                <span>{column}</span>
                <span className="text-muted-foreground">
                  {["best_price", "offers_count", "stock", "markup", "sale_price", "margin"].includes(column)
                    ? "number"
                    : "text"}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground text-xs">Одна строка — товар; закупка и продажа уже с наценкой.</p>
        </aside>
      </div>

      {result ? (
        result.error ? (
          <div className="rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-destructive text-sm">
            {result.error}
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-3">
              <p className="text-muted-foreground text-xs">
                {integer(result.rows.length)} строк · {result.ms} мс
              </p>
              <Button type="button" variant="outline" size="sm" onClick={() => setExportOpen(true)}>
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
                          <SqlCell column={column} value={row[column as keyof SqlRow]} />
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        )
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
