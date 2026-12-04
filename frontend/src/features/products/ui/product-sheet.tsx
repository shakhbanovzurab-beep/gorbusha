"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { MarkupKind, MarkupOverride } from "@/features/prices/domain/markup";

import { readCatalogProduct } from "../model/catalog-api";
import { CATEGORY_LABELS, markupLabel, money, shortDate } from "./format";
import { ProductOffers } from "./product-offers";

interface ProductSheetProps {
  row: CatalogRow | null;
  override: MarkupOverride | null;
  onClose: () => void;
  onOverride: (markup: MarkupOverride) => void;
  onClearOverride: () => void;
  onPrefer: (priceListId: string | null, placeKey: string, country: string) => void;
}

/** One product in a side sheet: every supplier offer, the markup editor and where the prices came from. */
export function ProductSheet({ row, override, onClose, onOverride, onClearOverride, onPrefer }: ProductSheetProps) {
  const [detail, setDetail] = useState<{ key: string; row: CatalogRow } | null>(null);
  const key = row?.product.key;

  useEffect(() => {
    if (!key) return;
    let active = true;
    void readCatalogProduct(key)
      .then((next) => {
        if (active) setDetail({ key, row: next });
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [key]);

  const shown = row && detail?.key === row.product.key ? withLatestPrices(detail.row, row) : row;

  return (
    <Sheet open={row !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        {shown ? (
          <ProductSheetBody
            key={shown.product.key}
            row={shown}
            override={override}
            onOverride={onOverride}
            onClearOverride={onClearOverride}
            onPrefer={onPrefer}
          />
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function withLatestPrices(detail: CatalogRow, row: CatalogRow): CatalogRow {
  return {
    ...detail,
    product: {
      ...detail.product,
      preferredPriceListId: row.product.preferredPriceListId ?? detail.product.preferredPriceListId,
    },
    markup: row.markup,
    purchase: row.purchase,
    sale: row.sale,
    margin: row.margin,
    marginPercent: row.marginPercent,
    markupPercent: row.markupPercent,
    stock: row.stock,
  };
}

function ProductSheetBody({
  row,
  override,
  onOverride,
  onClearOverride,
  onPrefer,
}: {
  row: CatalogRow;
  override: MarkupOverride | null;
  onOverride: (markup: MarkupOverride) => void;
  onClearOverride: () => void;
  onPrefer: (priceListId: string | null, placeKey: string, country: string) => void;
}) {
  const [kind, setKind] = useState<MarkupKind>(override?.kind ?? row.markup.kind);
  const [value, setValue] = useState(String(override?.value ?? row.markup.value));
  const parsed = Number(value.replace(",", "."));
  const valid = Number.isFinite(parsed);

  const history = [...new Map(row.product.offers.map((offer) => [offer.uploadedAt, offer])).values()].sort(
    (left, right) => right.uploadedAt.localeCompare(left.uploadedAt),
  );

  return (
    <>
      <SheetHeader>
        <SheetTitle>{row.product.name}</SheetTitle>
        <SheetDescription>
          {CATEGORY_LABELS[row.product.category]} · {row.product.brand} · {row.offersCount} предложений
        </SheetDescription>
      </SheetHeader>

      <div className="flex flex-col gap-6 px-4 pb-6">
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border">
          {[
            { key: "purchase", label: "Лучшая закупка", value: money(row.purchase) },
            { key: "sale", label: "Цена продажи", value: money(row.sale) },
            { key: "margin", label: "Маржа", value: `${row.margin >= 0 ? "+" : ""}${money(row.margin)}` },
            { key: "offers", label: "Предложений", value: String(row.offersCount) },
          ].map((cell) => (
            <div key={cell.key} className="flex flex-col gap-0.5 bg-card px-3 py-2.5">
              <dt className="text-muted-foreground text-xs">{cell.label}</dt>
              <dd className="font-semibold tabular-nums">{cell.value}</dd>
            </div>
          ))}
        </dl>

        <section className="flex flex-col gap-2">
          <h3 className="font-medium text-sm">Наценка</h3>
          <div className="flex flex-wrap items-end gap-2">
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
              {[
                { key: "percent" as const, label: "%" },
                { key: "fixed" as const, label: "₽" },
              ].map((option) => (
                <button
                  key={option.key}
                  type="button"
                  onClick={() => setKind(option.key)}
                  className={
                    kind === option.key
                      ? "rounded-md bg-background px-3 py-1 font-medium text-sm shadow-xs"
                      : "rounded-md px-3 py-1 text-muted-foreground text-sm"
                  }
                >
                  {option.label}
                </button>
              ))}
            </div>
            <div className="flex flex-1 flex-col gap-1">
              <Label htmlFor="sheet-markup" className="text-xs">
                Значение
              </Label>
              <Input id="sheet-markup" type="number" value={value} onChange={(event) => setValue(event.target.value)} />
            </div>
            <Button type="button" disabled={!valid} onClick={() => onOverride({ kind, value: parsed })}>
              Применить
            </Button>
            {override ? (
              <Button type="button" variant="ghost" onClick={onClearOverride}>
                Сбросить
              </Button>
            ) : null}
          </div>
          <p className="text-muted-foreground text-xs">
            Сейчас: {markupLabel(row.markup.kind, row.markup.value)} · {override ? "своя наценка" : "по правилам"}.
            Индивидуальная наценка важнее правил категории и поставщика.
          </p>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="font-medium text-sm">Предложения поставщиков</h3>
          <ProductOffers
            offers={row.product.offers}
            preferredPriceListId={row.product.preferredPriceListId ?? null}
            countryPreferences={row.product.countryPreferences}
            onPrefer={onPrefer}
          />
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="font-medium text-sm">История закупочной цены</h3>
          <ul className="flex flex-col divide-y rounded-lg border text-sm">
            {history.map((offer) => (
              <li key={offer.uploadedAt} className="flex items-center justify-between gap-3 px-3 py-2">
                <span className="text-muted-foreground">{shortDate(offer.uploadedAt)}</span>
                <span className="truncate">{offer.supplierName}</span>
                <span className="font-medium tabular-nums">{money(offer.price)}</span>
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground text-xs">По датам загруженных прайсов.</p>
        </section>
      </div>
    </>
  );
}
