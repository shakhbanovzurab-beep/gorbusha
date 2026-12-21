"use client";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { integer, money } from "@/features/store-portal/domain/format";

import type { StorePriceListDetail } from "../model/price-import";

/** The goods linked to one stored price list. */
export function PriceListDetailDialog({
  detail,
  onOpenChange,
}: {
  detail: StorePriceListDetail | null;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={detail !== null} onOpenChange={(next) => (next ? undefined : onOpenChange(false))}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{detail?.priceList.file_name ?? "Прайс"}</DialogTitle>
          <DialogDescription>{detail ? `Товаров в прайсе: ${integer(detail.products.length)}` : ""}</DialogDescription>
        </DialogHeader>
        {detail && detail.products.length > 0 ? (
          <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/50">
                  <TableHead className="px-3">Артикул</TableHead>
                  <TableHead className="px-3">Товар</TableHead>
                  <TableHead className="hidden px-3 md:table-cell">Категория</TableHead>
                  <TableHead className="px-3 text-end">Закупка</TableHead>
                  <TableHead className="px-3 text-end">Цена реализации</TableHead>
                  <TableHead className="px-3 text-end">Остаток</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {detail.products.map((product) => (
                  <TableRow key={product.id}>
                    <TableCell className="px-3 font-mono text-xs">{product.sku || "—"}</TableCell>
                    <TableCell className="px-3">{product.name}</TableCell>
                    <TableCell className="hidden px-3 text-muted-foreground md:table-cell">
                      {product.category || "—"}
                    </TableCell>
                    <TableCell className="px-3 text-end tabular-nums">
                      {product.purchasePrice === null ? "—" : money(product.purchasePrice)}
                    </TableCell>
                    <TableCell className="px-3 text-end tabular-nums">
                      {product.retailPrice === null ? "—" : money(product.retailPrice)}
                    </TableCell>
                    <TableCell className="px-3 text-end tabular-nums">{integer(product.stock)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <p className="rounded-lg border bg-muted/20 p-6 text-center text-muted-foreground text-sm">
            В этом прайсе пока нет товаров.
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
