"use client";

import { useMemo } from "react";

import { Combine } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { money } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import type { StoreProductRow } from "../model/products";

interface SupplierOffer {
  name: string;
  price: number;
  row: StoreProductRow;
}

interface Overlap {
  row: StoreProductRow;
  offers: SupplierOffer[];
  country: string;
  min: number;
  max: number;
  spread: number;
}

/** The same unique phone (model, storage, colour and country) offered by different suppliers. */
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
    const groups = new Map<string, { row: StoreProductRow; country: string; offers: Map<string, SupplierOffer> }>();
    for (const row of rows) {
      const country = row.best.country ?? "none";
      const key = `${row.product.key}|${country}`;
      const group = groups.get(key);
      const offer = { name: row.best.supplierName, price: row.price, row };
      if (group) {
        const known = group.offers.get(row.best.supplierId);
        if (!known || row.price < known.price) group.offers.set(row.best.supplierId, offer);
        if (row.price < group.row.price) group.row = row;
      } else {
        groups.set(key, {
          row,
          country,
          offers: new Map([[row.best.supplierId, offer]]),
        });
      }
    }
    return [...groups.values()]
      .filter((group) => group.offers.size > 1)
      .map((group): Overlap => {
        const offers = [...group.offers.values()].sort((left, right) => left.price - right.price);
        const min = offers[0]?.price ?? 0;
        const max = offers[offers.length - 1]?.price ?? 0;
        return { row: group.row, offers, country: group.country, min, max, spread: max - min };
      })
      .toSorted((left, right) => right.spread - left.spread);
  }, [rows]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Combine className="size-5" />
            Пересечения поставщиков
          </DialogTitle>
          <DialogDescription>
            Один и тот же телефон — модель, память, цвет и страна — у разных поставщиков. В списке видно, у кого
            дешевле.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/40">
                <TableHead className="px-3">Товар</TableHead>
                <TableHead className="px-3">Поставщики и цены</TableHead>
                <TableHead className="px-3 text-end">Разброс</TableHead>
                <TableHead className="px-3 text-center">Поставщиков</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {overlaps.map((overlap) => (
                <TableRow key={overlap.row.rowKey} className="cursor-pointer" onClick={() => onOpen(overlap.row)}>
                  <TableCell className="max-w-80 px-3 py-2 align-top">
                    <p className="truncate font-medium text-sm">{overlap.row.product.name}</p>
                    <p className="truncate text-muted-foreground text-xs">
                      {overlap.row.product.brand} · {overlap.country === "none" ? "Без страны" : overlap.country}
                    </p>
                  </TableCell>
                  <TableCell className="px-3 py-2 align-top">
                    <div className="flex flex-col gap-0.5">
                      {overlap.offers.map((offer) => (
                        <button
                          key={offer.row.rowKey}
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation();
                            onOpen(offer.row);
                          }}
                          className="flex items-center justify-between gap-4 rounded px-1 text-start text-xs hover:bg-muted"
                        >
                          <span className="truncate">{offer.name}</span>
                          <span
                            className={
                              offer.price === overlap.min
                                ? "shrink-0 font-medium text-emerald-600 tabular-nums dark:text-emerald-400"
                                : "shrink-0 text-muted-foreground tabular-nums"
                            }
                          >
                            {money(offer.price)}
                          </span>
                        </button>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell className="px-3 py-2 text-end align-top tabular-nums">
                    <Badge variant="secondary">{money(overlap.spread)}</Badge>
                  </TableCell>
                  <TableCell className="px-3 py-2 text-center align-top tabular-nums">
                    {integer(overlap.offers.length)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
