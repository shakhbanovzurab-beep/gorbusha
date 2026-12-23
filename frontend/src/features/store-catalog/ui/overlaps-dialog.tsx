"use client";

import { useDeferredValue, useMemo, useState } from "react";

import { Combine, Search } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { countryName } from "@/features/prices/domain/places";
import { countryFlag, money } from "@/features/products/model/format";
import { integer } from "@/features/store-portal/domain/format";

import { type Overlap, type OverlapSort, overlapsOf, visibleOverlaps } from "../model/overlaps";
import type { StoreProductRow } from "../model/products";

const SORTS: { value: OverlapSort; label: string }[] = [
  { value: "saving", label: "Наибольшая выгода" },
  { value: "spread", label: "Наибольшая разница" },
  { value: "price", label: "Сначала дешёвые" },
  { value: "name", label: "По названию" },
];

/** Идентичные товары разных поставщиков — модель, память, цвет и страна совпадают — и у кого дешевле. */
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
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<OverlapSort>("saving");
  const deferred = useDeferredValue(query);
  const overlaps = useMemo(() => overlapsOf(rows), [rows]);
  const visible = useMemo(() => visibleOverlaps(overlaps, deferred, sort), [overlaps, deferred, sort]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Combine className="size-5" aria-hidden="true" />
            Пересечения поставщиков
          </DialogTitle>
          <DialogDescription>
            Один и тот же товар — модель, память, цвет и страна совпадают — у разных поставщиков. Лучшая цена выделена.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden="true" />
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Найти товар"
              aria-label="Найти товар среди пересечений"
              className="pl-8"
            />
          </div>
          <Select value={sort} onValueChange={(value) => setSort(value as OverlapSort)}>
            <SelectTrigger className="sm:w-56" aria-label="Порядок">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SORTS.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-muted-foreground text-xs tabular-nums sm:w-28 sm:text-end">
            {integer(visible.length)} из {integer(overlaps.length)}
          </p>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {visible.length === 0 ? (
            <p className="py-12 text-center text-muted-foreground text-sm">
              {overlaps.length === 0 ? "Одинаковых товаров у разных поставщиков пока нет." : "Ничего не найдено."}
            </p>
          ) : (
            <ul className="flex flex-col gap-2">
              {visible.map((overlap) => (
                <OverlapCard key={overlap.key} overlap={overlap} onOpen={onOpen} />
              ))}
            </ul>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function OverlapCard({ overlap, onOpen }: { overlap: Overlap; onOpen: (row: StoreProductRow) => void }) {
  const product = overlap.row.product;
  const traits = [
    product.storage,
    product.color,
    overlap.country ? `${countryFlag(overlap.country)} ${countryName(overlap.country)}` : "Без страны",
  ].filter(Boolean);
  return (
    <li className="rounded-lg border p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-medium text-sm">{product.name}</p>
          <p className="truncate text-muted-foreground text-xs">
            {product.brand} · {traits.join(" · ")}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Badge variant="secondary" className="tabular-nums">
            −{money(overlap.spread)}
          </Badge>
          <Badge className="bg-emerald-600 text-white tabular-nums dark:bg-emerald-500">
            выгода {Math.round(overlap.saving * 100)}%
          </Badge>
        </div>
      </div>
      <ol className="mt-2 grid gap-1 sm:grid-cols-2">
        {overlap.offers.map((offer, index) => (
          <li key={offer.row.rowKey}>
            <button
              type="button"
              onClick={() => onOpen(offer.row)}
              className="flex w-full items-center justify-between gap-3 rounded-md px-2 py-1.5 text-start text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
            >
              <span className="min-w-0 truncate">
                {offer.supplierName}
                {offer.stock !== null ? (
                  <span className="text-muted-foreground text-xs"> · {integer(offer.stock)} шт</span>
                ) : null}
              </span>
              <span
                className={
                  index === 0
                    ? "shrink-0 font-medium text-emerald-600 tabular-nums dark:text-emerald-400"
                    : "shrink-0 text-muted-foreground tabular-nums"
                }
              >
                {money(offer.price)}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </li>
  );
}
