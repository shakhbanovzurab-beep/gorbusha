"use client";

import { useMemo } from "react";

import { Combine } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { modelOf } from "@/features/products/model/catalog-analytics";
import { money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import type { StoreProductRow } from "../model/products";

interface Overlap {
  row: StoreProductRow;
  suppliers: number;
  names: string[];
  country: string;
  min: number;
  max: number;
  spread: number;
}

/** Products whose same model, storage and country are offered by more than one supplier. */
export function OverlapsDialog({
  open,
  onOpenChange,
  rows,
  onOpen,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  rows: StoreProductRow[];
  onOpen: (row: StoreProductRow) => void;
}) {
  const overlaps = useMemo(() => {
    const groups = new Map<
      string,
      { row: StoreProductRow; suppliers: Map<string, string>; country: string; prices: number[] }
    >();
    for (const row of rows) {
      const country = row.best.country ?? "none";
      const storage =
        row.product.storage ??
        row.product.name
          .match(/\b\d+\s?(?:GB|TB)\b/i)?.[0]
          ?.replace(/\s+/g, " ")
          .toUpperCase() ??
        "";
      const key = `${row.product.brand}|${modelOf(row.product.name)}|${storage}|${country}`;
      const group = groups.get(key);
      if (group) {
        group.suppliers.set(row.best.supplierId, row.best.supplierName);
        group.prices.push(row.price);
        if (row.price < group.row.price) group.row = row;
      } else {
        groups.set(key, {
          row,
          suppliers: new Map([[row.best.supplierId, row.best.supplierName]]),
          country,
          prices: [row.price],
        });
      }
    }
    return [...groups.values()]
      .filter((group) => group.suppliers.size > 1)
      .map((group): Overlap => {
        const min = Math.min(...group.prices);
        const max = Math.max(...group.prices);
        const names = [...group.suppliers.values()].sort((left, right) => left.localeCompare(right, "ru"));
        return {
          row: group.row,
          suppliers: names.length,
          names,
          country: group.country,
          min,
          max,
          spread: max - min,
        };
      })
      .toSorted((left, right) => right.spread - left.spread);
  }, [rows]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Combine className="size-5" />
            Пересечения поставщиков
          </DialogTitle>
          <DialogDescription>
            Одна модель, память и страна у нескольких поставщиков. Чем больше разброс цен, тем выгоднее сравнить
            предложения.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/40">
                <TableHead className="px-3">Товар</TableHead>
                <TableHead className="px-3 text-end">Мин.</TableHead>
                <TableHead className="px-3 text-end">Макс.</TableHead>
                <TableHead className="px-3 text-end">Разброс</TableHead>
                <TableHead className="px-3 text-center">Поставщиков</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {overlaps.map((overlap) => (
                <TableRow key={overlap.row.rowKey} className="cursor-pointer" onClick={() => onOpen(overlap.row)}>
                  <TableCell className="max-w-80 px-3 py-2">
                    <p className="truncate font-medium text-sm">{overlap.row.product.name}</p>
                    <p className="truncate text-muted-foreground text-xs">
                      {overlap.country === "none" ? "Без страны" : overlap.country} · {overlap.names.join(" · ")}
                    </p>
                  </TableCell>
                  <TableCell className="px-3 text-end tabular-nums">{money(overlap.min)}</TableCell>
                  <TableCell className="px-3 text-end tabular-nums">{money(overlap.max)}</TableCell>
                  <TableCell className="px-3 text-end tabular-nums">
                    <Badge variant="secondary">{money(overlap.spread)}</Badge>
                  </TableCell>
                  <TableCell className="px-3 text-center tabular-nums">{integer(overlap.suppliers)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
