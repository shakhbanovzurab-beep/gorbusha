"use client";

import { useEffect, useState } from "react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { readCatalogProduct } from "../model/catalog-api";
import { CATEGORY_LABELS } from "../model/category-labels";
import { money, shortDate } from "../model/format";
import { ProductOffers } from "./product-offers";

interface ProductSheetProps {
  row: CatalogRow | null;
  onClose: () => void;
  onPrefer: (priceListId: string | null, country: string) => void;
}

/** One product in a side sheet: every offer and where the prices came from. */
export function ProductSheet({ row, onClose, onPrefer }: ProductSheetProps) {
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

  const shown = row && detail?.key === row.product.key ? withLatestPriceList(detail.row, row) : row;

  return (
    <Sheet open={row !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        {shown ? <ProductSheetBody key={shown.product.key} row={shown} onPrefer={onPrefer} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function withLatestPriceList(detail: CatalogRow, row: CatalogRow): CatalogRow {
  return {
    ...detail,
    product: {
      ...detail.product,
      preferredPriceListId: row.product.preferredPriceListId ?? detail.product.preferredPriceListId,
    },
    purchase: row.purchase,
    stock: row.stock,
  };
}

function ProductSheetBody({
  row,
  onPrefer,
}: {
  row: CatalogRow;
  onPrefer: (priceListId: string | null, country: string) => void;
}) {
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
            { key: "purchase", label: "Цена", value: money(row.purchase) },
            { key: "offers", label: "Предложений", value: String(row.offersCount) },
          ].map((cell) => (
            <div key={cell.key} className="flex flex-col gap-0.5 bg-card px-3 py-2.5">
              <dt className="text-muted-foreground text-xs">{cell.label}</dt>
              <dd className="font-semibold tabular-nums">{cell.value}</dd>
            </div>
          ))}
        </dl>

        <section className="flex flex-col gap-2">
          <h3 className="font-medium text-sm">Предложения из прайс-листов</h3>
          <ProductOffers
            offers={row.product.offers}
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
                <span className="truncate text-muted-foreground">{offer.sku ?? "Прайс-лист"}</span>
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
