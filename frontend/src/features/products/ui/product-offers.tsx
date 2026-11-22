import { Star } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";

import { money, placeLabel, shortDate, stockLabel } from "./format";

/** Every offer for one product, cheapest first; the best one is tinted and marked. */
export function ProductOffers({ offers }: { offers: CatalogOffer[] }) {
  return (
    <div className="rounded-lg border bg-background">
      <Table className="min-w-[620px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-3 text-start">Поставщик</TableHead>
            <TableHead className="px-3 text-start">Страна</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="px-3 text-start">Артикул</TableHead>
            <TableHead className="px-3 text-start">Обновлён</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {offers.map((offer, index) => (
            <TableRow key={offer.id} className={index === 0 ? "bg-emerald-500/5" : undefined}>
              <TableCell className="px-3">
                <span className="flex items-center gap-2">
                  <span className="truncate">{offer.supplierName}</span>
                  {index === 0 ? (
                    <Badge variant="secondary" className="gap-1">
                      <Star className="size-3 text-emerald-600" aria-hidden="true" />
                      Лучшая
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
    </div>
  );
}
