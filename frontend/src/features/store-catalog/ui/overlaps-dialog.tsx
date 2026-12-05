"use client";

import { useMemo } from "react";

import { Combine } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import type { StoreProductRow } from "../model/products";

/** Products whose offers differ between suppliers: where choosing another supplier wins the most. */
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
  const overlaps = useMemo(
    () =>
      rows
        .filter((row) => row.supplierCount > 1 || row.offerSpread > 0)
        .toSorted((left, right) => right.offerSpread - left.offerSpread),
    [rows],
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Combine className="size-5" />
            Пересечения поставщиков
          </DialogTitle>
          <DialogDescription>
            Товары, которые есть у нескольких поставщиков. Чем больше разброс цен, тем выгоднее сравнить предложения.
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
              {overlaps.map((row) => {
                const prices = row.product.offers.map((offer) => offer.price);
                const min = Math.min(...prices);
                const max = Math.max(...prices);
                return (
                  <TableRow key={row.rowKey} className="cursor-pointer" onClick={() => onOpen(row)}>
                    <TableCell className="max-w-80 px-3 py-2">
                      <p className="truncate font-medium text-sm">{row.product.name}</p>
                      <p className="truncate text-muted-foreground text-xs">{row.product.brand}</p>
                    </TableCell>
                    <TableCell className="px-3 text-end tabular-nums">{money(min)}</TableCell>
                    <TableCell className="px-3 text-end tabular-nums">{money(max)}</TableCell>
                    <TableCell className="px-3 text-end tabular-nums">
                      <Badge variant="secondary">{money(row.offerSpread)}</Badge>
                    </TableCell>
                    <TableCell className="px-3 text-center tabular-nums">{integer(row.supplierCount)}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
