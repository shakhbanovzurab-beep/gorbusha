"use client";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";
import { money, placeLabel, shortDate, stockLabel } from "@/features/products/model/format";
import { useIsMobile } from "@/hooks/use-mobile";

import { priceWithMarkup, type StoreMarkup } from "../domain/markup";
import type { ProductDetails } from "../model/product-details";

/** Все предложения товара: таблица на широком экране, карточки на телефоне и планшете. */
export function ProductOffersTable({
  details,
  markup,
  selectedId,
}: {
  details: ProductDetails;
  markup: StoreMarkup;
  selectedId: string;
}) {
  const mobile = useIsMobile();
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-medium text-sm">Все предложения</h3>
        <span className="text-muted-foreground text-xs">отсортированы по цене</span>
      </div>
      {mobile ? (
        <ul className="flex flex-col divide-y rounded-lg border">
          {details.offers.map((offer) => (
            <OfferCard
              key={offer.id}
              offer={offer}
              sale={priceWithMarkup(offer.price, markup)}
              selected={offer.id === selectedId}
              cheapest={offer.price === details.minPrice}
            />
          ))}
        </ul>
      ) : (
        <Table className="min-w-[760px]">
          <TableHeader>
            <TableRow>
              <TableHead className="px-3 text-start">Поставщик</TableHead>
              <TableHead className="px-3 text-start">Страна</TableHead>
              <TableHead className="px-3 text-start">Артикул</TableHead>
              <TableHead className="px-3 text-end">Закупка</TableHead>
              <TableHead className="px-3 text-end">Продажа</TableHead>
              <TableHead className="px-3 text-end">Остаток</TableHead>
              <TableHead className="px-3 text-start">Обновлено</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {details.offers.map((offer) => (
              <OfferRow
                key={offer.id}
                offer={offer}
                sale={priceWithMarkup(offer.price, markup)}
                selected={offer.id === selectedId}
                cheapest={offer.price === details.minPrice}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  );
}

function OfferMarks({ selected, cheapest }: { selected: boolean; cheapest: boolean }) {
  if (selected) {
    return (
      <Badge variant="secondary" className="font-normal">
        Выбрано
      </Badge>
    );
  }
  if (cheapest) {
    return (
      <Badge variant="outline" className="font-normal">
        Минимум
      </Badge>
    );
  }
  return null;
}

function OfferCard({
  offer,
  sale,
  selected,
  cheapest,
}: {
  offer: CatalogOffer;
  sale: number;
  selected: boolean;
  cheapest: boolean;
}) {
  return (
    <li className={selected ? "flex flex-col gap-2 bg-emerald-500/5 p-3" : "flex flex-col gap-2 p-3"}>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="min-w-0 break-words font-medium text-sm">{offer.supplierName}</span>
        <OfferMarks selected={selected} cheapest={cheapest} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-muted-foreground text-xs">
          {placeLabel(offer)} · {offer.sku ?? "—"}
        </span>
        <span className="text-muted-foreground text-xs">{shortDate(offer.uploadedAt)}</span>
      </div>
      <div className="grid grid-cols-3 gap-2 border-t pt-2 text-xs">
        <span className="flex flex-col gap-0.5">
          <span className="text-muted-foreground">Закупка</span>
          <span className="font-medium tabular-nums">{money(offer.price)}</span>
        </span>
        <span className="flex flex-col gap-0.5">
          <span className="text-muted-foreground">Продажа</span>
          <span className="font-medium tabular-nums">{money(sale)}</span>
        </span>
        <span className="flex flex-col gap-0.5">
          <span className="text-muted-foreground">Остаток</span>
          <span>{stockLabel(offer.stock)}</span>
        </span>
      </div>
    </li>
  );
}

function OfferRow({
  offer,
  sale,
  selected,
  cheapest,
}: {
  offer: CatalogOffer;
  sale: number;
  selected: boolean;
  cheapest: boolean;
}) {
  return (
    <TableRow className={selected ? "bg-emerald-500/5" : undefined}>
      <TableCell className="px-3">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <span className="max-w-56 truncate font-medium" title={offer.supplierName}>
            {offer.supplierName}
          </span>
          <OfferMarks selected={selected} cheapest={cheapest} />
        </div>
      </TableCell>
      <TableCell className="px-3">{placeLabel(offer)}</TableCell>
      <TableCell className="px-3 font-mono text-muted-foreground text-xs">{offer.sku ?? "—"}</TableCell>
      <TableCell className="px-3 text-end font-medium tabular-nums">{money(offer.price)}</TableCell>
      <TableCell className="px-3 text-end font-medium tabular-nums">{money(sale)}</TableCell>
      <TableCell className="px-3 text-end text-muted-foreground">{stockLabel(offer.stock)}</TableCell>
      <TableCell className="whitespace-nowrap px-3 text-muted-foreground">{shortDate(offer.uploadedAt)}</TableCell>
    </TableRow>
  );
}
