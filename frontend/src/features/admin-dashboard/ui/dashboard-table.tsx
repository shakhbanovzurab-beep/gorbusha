"use client";

import { useMemo, useState } from "react";

import { cn } from "cn";
import { ArrowDown, ArrowUp, Download, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useIsMobile } from "@/hooks/use-mobile";
import { matchesSearch, searchScore } from "@/lib/search/match";

import { downloadCsv } from "../model/csv";
import { type DashboardColumn, DashboardTableCards } from "./dashboard-table-cards";

type Props<T> = {
  title: string;
  rows: T[];
  columns: DashboardColumn<T>[];
  rowKey: (row: T) => string;
  searchText: (row: T) => string;
  status: (row: T) => string;
  statusOptions: { value: string; label: string }[];
  csvName: string;
  empty: string;
};

/** A sortable, searchable, CSV-exportable table over the dashboard's live rows. */
export function DashboardTable<T>({
  title,
  rows,
  columns,
  rowKey,
  searchText,
  status,
  statusOptions,
  csvName,
  empty,
}: Props<T>) {
  const mobile = useIsMobile();
  const [query, setQuery] = useState("");
  const [wanted, setWanted] = useState("all");
  const [sort, setSort] = useState<{ key: string; down: boolean } | null>(null);

  const visible = useMemo(() => {
    const needle = query.trim();
    const filtered = rows.filter(
      (row) => (wanted === "all" || status(row) === wanted) && (!needle || matchesSearch(needle, [searchText(row)])),
    );
    if (sort) {
      const column = columns.find((item) => item.key === sort.key);
      if (!column) return filtered;
      const direction = sort.down ? -1 : 1;
      return filtered.toSorted((left, right) => {
        const a = column.value(left);
        const b = column.value(right);
        if (a === b) return 0;
        if (a === null) return 1;
        if (b === null) return -1;
        if (typeof a === "number" && typeof b === "number") return (a - b) * direction;
        return String(a).localeCompare(String(b), "ru") * direction;
      });
    }
    if (!needle) return filtered;
    return filtered.toSorted(
      (left, right) => searchScore(needle, [searchText(right)]) - searchScore(needle, [searchText(left)]),
    );
  }, [columns, query, rows, sort, status, searchText, wanted]);

  function exportCsv() {
    downloadCsv(
      csvName,
      columns.map((column) => column.label),
      visible.map((row) => columns.map((column) => column.value(row))),
    );
  }

  return (
    <section className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end sm:justify-between">
        <div>
          <h2 className="font-semibold text-lg tracking-tight sm:text-xl">{title}</h2>
          <p className="text-muted-foreground text-sm">
            {visible.length} из {rows.length}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-0 flex-1 basis-full sm:min-w-52 sm:basis-auto">
            <Search className="absolute start-2.5 top-2.5 size-4 text-muted-foreground" aria-hidden="true" />
            <Input
              className="ps-8"
              placeholder="Поиск"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              aria-label={`Поиск: ${title}`}
            />
          </div>
          <select
            className="h-9 rounded-md border bg-background px-2 text-sm"
            value={wanted}
            onChange={(event) => setWanted(event.target.value)}
            aria-label={`Статус: ${title}`}
          >
            {statusOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <Button variant="outline" size="sm" onClick={exportCsv} disabled={visible.length === 0}>
            <Download data-icon="inline-start" />
            CSV
          </Button>
        </div>
      </div>

      {mobile ? (
        <DashboardTableCards rows={visible} columns={columns} rowKey={rowKey} empty={empty} />
      ) : (
        <div className="overflow-x-auto rounded-xl border">
          <Table className="**:data-[slot='table-cell']:px-3 **:data-[slot='table-head']:px-3">
            <TableHeader className="bg-muted/40">
              <TableRow>
                {columns.map((column) => (
                  <TableHead key={column.key} className={cn(column.align === "right" && "text-right")}>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 whitespace-nowrap"
                      onClick={() =>
                        setSort((current) =>
                          current?.key === column.key
                            ? { key: column.key, down: !current.down }
                            : { key: column.key, down: true },
                        )
                      }
                    >
                      {column.label}
                      {sort?.key === column.key ? (
                        sort.down ? (
                          <ArrowDown className="size-3" />
                        ) : (
                          <ArrowUp className="size-3" />
                        )
                      ) : null}
                    </button>
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {visible.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={columns.length} className="py-8 text-center text-muted-foreground">
                    {empty}
                  </TableCell>
                </TableRow>
              ) : (
                visible.map((row) => (
                  <TableRow key={rowKey(row)}>
                    {columns.map((column) => (
                      <TableCell
                        key={column.key}
                        className={cn("whitespace-nowrap", column.align === "right" && "text-right tabular-nums")}
                      >
                        {column.render ? column.render(row) : column.value(row)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  );
}
