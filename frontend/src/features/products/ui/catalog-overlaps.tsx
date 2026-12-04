"use client";

import { useMemo, useRef, useState } from "react";

import { cn } from "cn";
import { Loader2, Search } from "lucide-react";
import { toast } from "sonner";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { readCatalogProduct, updateCatalogProduct } from "../model/catalog-api";
import { ProductOffers } from "./product-offers";

/** How many countries have a supplier chosen; a null choice means the cheapest offer. */
function chosenCountries(preferences: Record<string, string | null> | undefined): number {
  return Object.values(preferences ?? {}).filter((priceListId) => priceListId !== null).length;
}

/**
 * The tool for overlapping price lists: every product that comes from more than one list,
 * and the offer the stores should see. The cheapest offer answers until the person chooses.
 */
export function CatalogOverlaps({
  open,
  onOpenChange,
  rows,
  onRowUpdated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  rows: CatalogRow[];
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [detail, setDetail] = useState<{ key: string; row: CatalogRow } | null>(null);
  const [loading, setLoading] = useState(false);

  const overlaps = useMemo(
    () =>
      rows
        .filter((row) => (row.overlapVendors ?? 0) > 1)
        .toSorted((left, right) => left.product.name.localeCompare(right.product.name)),
    [rows],
  );
  const needle = query.trim().toLocaleLowerCase();
  const shown = needle
    ? overlaps.filter(
        (row) =>
          row.product.name.toLocaleLowerCase().includes(needle) ||
          row.product.brand.toLocaleLowerCase().includes(needle),
      )
    : overlaps;

  const request = useRef(0);
  const choose = (key: string) => {
    const ticket = ++request.current;
    setActiveKey(key);
    setDetail(null);
    setLoading(true);
    void readCatalogProduct(key)
      .then((row) => {
        if (ticket === request.current) setDetail({ key, row });
      })
      .catch(() => {
        if (ticket === request.current) toast.error("Не удалось прочитать предложения товара");
      })
      .finally(() => {
        if (ticket === request.current) setLoading(false);
      });
  };

  const change = (next: boolean) => {
    if (!next) {
      request.current += 1;
      setActiveKey(null);
      setDetail(null);
      setLoading(false);
    }
    onOpenChange(next);
  };

  const prefer = (priceListId: string | null, country: string) => {
    if (!detail) return;
    const key = detail.row.product.key;
    const countryPreferences = { ...detail.row.product.countryPreferences };
    if (priceListId === null) delete countryPreferences[country];
    else countryPreferences[country] = priceListId;
    void updateCatalogProduct(key, { countryPreferences })
      .then((row) => {
        onRowUpdated(row, key);
        setDetail({ key, row });
      })
      .catch(() => toast.error("Не удалось выбрать предложение для витрины"));
  };

  const active = detail?.key === activeKey ? detail.row : null;
  let pane: React.ReactNode;
  if (loading) {
    pane = (
      <div className="flex h-40 items-center justify-center">
        <Loader2 className="size-5 animate-spin text-muted-foreground" aria-label="Загружается" />
      </div>
    );
  } else if (active) {
    pane = (
      <div className="flex flex-col gap-3">
        <div>
          <h3 className="font-medium" dir="auto">
            {active.product.name}
          </h3>
          <p className="text-muted-foreground text-xs">
            {active.product.brand} · поставщиков в одной стране: {active.overlapVendors ?? 1}
          </p>
        </div>
        <ProductOffers
          offers={active.product.offers}
          countryPreferences={active.product.countryPreferences}
          onPrefer={prefer}
        />
      </div>
    );
  } else {
    pane = (
      <p className="flex h-40 items-center justify-center text-center text-muted-foreground text-sm">
        Выберите товар слева — покажу его предложения от разных поставщиков.
      </p>
    );
  }

  return (
    <Dialog open={open} onOpenChange={change}>
      <DialogContent className="flex max-h-[88dvh] flex-col gap-3 sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>Пересечения прайс-листов</DialogTitle>
          <DialogDescription>
            Товары одной конфигурации и страны от разных поставщиков. Выберите, чьё предложение видят магазины; пока
            ничего не выбрано — показывается самое дешёвое.
          </DialogDescription>
        </DialogHeader>

        <div className="grid min-h-0 flex-1 gap-3 md:grid-cols-[19rem_minmax(0,1fr)]">
          <div className="flex min-h-0 flex-col gap-2">
            <div className="relative">
              <Search
                className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Найти товар"
                aria-label="Найти товар среди пересечений"
                className="ps-8"
              />
            </div>
            <p className="text-muted-foreground text-xs">
              {shown.length} из {overlaps.length} пересечений
            </p>
            <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border">
              {shown.map((row) => (
                <button
                  key={row.product.key}
                  type="button"
                  onClick={() => choose(row.product.key)}
                  className={cn(
                    "flex w-full flex-col items-start gap-0.5 border-b px-3 py-2 text-start last:border-0",
                    row.product.key === activeKey ? "bg-muted/60" : "hover:bg-muted/40",
                  )}
                >
                  <span className="line-clamp-2 font-medium text-sm" dir="auto">
                    {row.product.name}
                  </span>
                  <span className="text-muted-foreground text-xs">
                    {row.product.brand} · поставщиков в одной стране: {row.overlapVendors ?? 1} ·{" "}
                    {chosenCountries(row.product.countryPreferences) > 0
                      ? `выбрано стран: ${chosenCountries(row.product.countryPreferences)}`
                      : row.product.best.supplierName}
                  </span>
                </button>
              ))}
              {shown.length === 0 ? (
                <p className="px-3 py-6 text-center text-muted-foreground text-sm">Ничего не найдено.</p>
              ) : null}
            </div>
          </div>

          <div className="min-h-0 overflow-y-auto rounded-lg border bg-background p-3">{pane}</div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
