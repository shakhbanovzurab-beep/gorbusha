"use client";

import { useId, useMemo } from "react";

import { Star } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";
import { countryName } from "@/features/prices/domain/places";
import { useIsMobile } from "@/hooks/use-mobile";

import { countryFlag, money, shortDate, stockLabel } from "../model/format";
import { ProductOffersCards } from "./product-offers-cards";

/**
 * Every offer for one product, grouped by country. A country's price list is chosen on its
 * own radio group, so one model can come from Japan by one list and from India by another.
 */
export function ProductOffers({
  offers,
  countryPreferences = {},
  onPrefer,
}: {
  offers: CatalogOffer[];
  countryPreferences?: Record<string, string | null>;
  onPrefer?: (priceListId: string | null, country: string) => void;
}) {
  const groups = useMemo(() => {
    const found = new Map<string, CatalogOffer[]>();
    for (const offer of offers) {
      const country = offer.country ?? "none";
      found.set(country, [...(found.get(country) ?? []), offer]);
    }
    return [...found.entries()].toSorted(([left], [right]) => left.localeCompare(right, "ru"));
  }, [offers]);

  if (groups.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      {groups.map(([country, group]) => (
        <OfferGroup
          key={country}
          country={country}
          offers={group}
          countryPreference={countryPreferences[country]}
          onPrefer={onPrefer}
        />
      ))}
    </div>
  );
}

function OfferGroup({
  country,
  offers,
  countryPreference,
  onPrefer,
}: {
  country: string;
  offers: CatalogOffer[];
  countryPreference: string | null | undefined;
  onPrefer?: (priceListId: string | null, country: string) => void;
}) {
  const group = useId();
  const mobile = useIsMobile();
  const cheapest = offers[0]?.priceListId ?? null;
  const selected = countryPreference ?? cheapest;
  return (
    <div className="rounded-lg border bg-background">
      <div className="flex items-center justify-between gap-3 border-b bg-muted/40 px-3 py-2">
        <span className="font-medium text-sm">
          {country === "none" ? "Без страны" : `${countryFlag(country)} ${countryName(country)}`}
        </span>
        <span className="text-muted-foreground text-xs">{offers.length} предложений</span>
      </div>
      {mobile ? (
        <ProductOffersCards offers={offers} group={group} selected={selected} country={country} onPrefer={onPrefer} />
      ) : (
        <Table className="min-w-[620px]">
          <TableHeader>
            <TableRow>
              <TableHead className="w-10 px-3 text-start">
                <span className="sr-only">Витрина</span>
              </TableHead>
              <TableHead className="px-3 text-start">Прайс-лист</TableHead>
              <TableHead className="px-3 text-end">Цена</TableHead>
              <TableHead className="px-3 text-end">Остаток</TableHead>
              <TableHead className="px-3 text-start">Артикул</TableHead>
              <TableHead className="px-3 text-start">Обновлён</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {offers.map((offer) => (
              <TableRow key={offer.id} className={offer.priceListId === selected ? "bg-emerald-500/5" : undefined}>
                <TableCell className="px-3">
                  {onPrefer ? (
                    <input
                      type="radio"
                      name={group}
                      checked={offer.priceListId === selected}
                      onChange={() => onPrefer(offer.priceListId, country)}
                      aria-label={`Показывать магазинам: прайс-лист от ${shortDate(offer.uploadedAt)}`}
                      className="size-4 accent-primary"
                    />
                  ) : null}
                </TableCell>
                <TableCell className="px-3">
                  <span className="flex items-center gap-2">
                    <span className="truncate">Прайс-лист от {shortDate(offer.uploadedAt)}</span>
                    {offer.priceListId === selected ? (
                      <Badge variant="secondary" className="gap-1">
                        <Star className="size-3 text-emerald-600" aria-hidden="true" />
                        Витрина
                      </Badge>
                    ) : null}
                  </span>
                </TableCell>
                <TableCell className="px-3 text-end font-medium tabular-nums">{money(offer.price)}</TableCell>
                <TableCell className="px-3 text-end text-muted-foreground tabular-nums">
                  {stockLabel(offer.stock)}
                </TableCell>
                <TableCell className="px-3 font-mono text-muted-foreground text-xs">{offer.sku ?? "—"}</TableCell>
                <TableCell className="whitespace-nowrap px-3 text-muted-foreground">
                  {shortDate(offer.uploadedAt)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {onPrefer ? (
        <div className="flex justify-end border-t px-3 py-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => onPrefer(null, country)}>
            Показывать самое дешёвое
          </Button>
        </div>
      ) : null}
    </div>
  );
}
