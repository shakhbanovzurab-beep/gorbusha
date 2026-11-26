import { useId } from "react";

import { Star } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";

import { money, placeLabel, shortDate, stockLabel } from "./format";

/** Every offer for one product, cheapest first; the chosen one is what the stores see. */
export function ProductOffers({
  offers,
  preferredPriceListId = null,
  onPrefer,
}: {
  offers: CatalogOffer[];
  preferredPriceListId?: string | null;
  onPrefer?: (priceListId: string | null, placeKey: string) => void;
}) {
  const group = useId();
  // Витрина — одно предложение: то, что API назвал лучшим; прайс лишь выбирает его.
  const shown = offers.find((offer) => offer.best)?.id ?? null;
  return (
    <div className="rounded-lg border bg-background">
      <Table className="min-w-[620px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="w-10 px-3 text-start">
              <span className="sr-only">Витрина</span>
            </TableHead>
            <TableHead className="px-3 text-start">Поставщик</TableHead>
            <TableHead className="px-3 text-start">Страна</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="px-3 text-start">Артикул</TableHead>
            <TableHead className="px-3 text-start">Обновлён</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {offers.map((offer) => (
            <TableRow key={offer.id} className={offer.best ? "bg-emerald-500/5" : undefined}>
              <TableCell className="px-3">
                {onPrefer ? (
                  <input
                    type="radio"
                    name={group}
                    checked={offer.id === shown}
                    onChange={() => onPrefer(offer.priceListId, offer.placeKey ?? "none")}
                    aria-label={`Показывать магазинам: ${offer.supplierName}`}
                    className="size-4 accent-primary"
                  />
                ) : null}
              </TableCell>
              <TableCell className="px-3">
                <span className="flex items-center gap-2">
                  <span className="truncate">{offer.supplierName}</span>
                  {offer.best ? (
                    <Badge variant="secondary" className="gap-1">
                      <Star className="size-3 text-emerald-600" aria-hidden="true" />
                      Витрина
                    </Badge>
                  ) : null}
                </span>
              </TableCell>
              <TableCell className="whitespace-nowrap px-3">{placeLabel(offer)}</TableCell>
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
      {preferredPriceListId && onPrefer ? (
        <div className="flex justify-end border-t px-3 py-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => onPrefer(null, "none")}>
            Показывать самое дешёвое
          </Button>
        </div>
      ) : null}
    </div>
  );
}
