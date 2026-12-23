"use client";

import { Star } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { CatalogOffer } from "@/features/prices/domain/catalog";

import { money, shortDate, stockLabel } from "../model/format";

/** Предложения одного прайс-листа на узком экране: те же поля, что в таблице, но без боковой прокрутки. */
export function ProductOffersCards({
  offers,
  group,
  selected,
  country,
  onPrefer,
}: {
  offers: CatalogOffer[];
  group: string;
  selected: string | null;
  country: string;
  onPrefer?: (priceListId: string | null, country: string) => void;
}) {
  return (
    <ul className="flex flex-col divide-y">
      {offers.map((offer) => {
        const active = offer.priceListId === selected;
        return (
          <li
            key={offer.id}
            className={active ? "flex flex-col gap-2 bg-emerald-500/5 p-3" : "flex flex-col gap-2 p-3"}
          >
            <div className="flex items-start gap-2.5">
              {onPrefer ? (
                <input
                  type="radio"
                  name={group}
                  checked={active}
                  onChange={() => onPrefer(offer.priceListId, country)}
                  aria-label={`Показывать магазинам: прайс-лист от ${shortDate(offer.uploadedAt)}`}
                  className="mt-1 size-4 shrink-0 accent-primary"
                />
              ) : null}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-sm">Прайс-лист от {shortDate(offer.uploadedAt)}</span>
                  {active ? (
                    <Badge variant="secondary" className="gap-1">
                      <Star className="size-3 text-emerald-600" aria-hidden="true" />
                      Витрина
                    </Badge>
                  ) : null}
                </div>
                <div className="mt-1 flex items-baseline justify-between gap-3">
                  <span className="text-muted-foreground text-xs">
                    Остаток: {stockLabel(offer.stock)}
                    {offer.sku ? ` · ${offer.sku}` : ""}
                  </span>
                  <span className="shrink-0 font-medium tabular-nums">{money(offer.price)}</span>
                </div>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
