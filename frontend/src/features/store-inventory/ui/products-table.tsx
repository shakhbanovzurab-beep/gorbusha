import { ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { integer, money } from "@/features/store-portal/domain/format";

import { PRODUCT_SOURCE_LABELS, type StoreProduct, productKey } from "../domain/product";

const stockClass = (stock: number) => {
  if (stock < 0) return "font-medium text-destructive tabular-nums";
  if (stock === 0) return "text-muted-foreground tabular-nums";
  return "font-medium text-emerald-700 tabular-nums dark:text-emerald-400";
};

/** Список «Моих товаров»: закупки и ручные позиции с остатком и ценами. */
export function ProductsTable({
  products,
  onOpen,
}: {
  products: StoreProduct[];
  onOpen: (product: StoreProduct) => void;
}) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table className="min-w-[900px]">
        <TableHeader>
          <TableRow>
            <TableHead className="px-4">Товар</TableHead>
            <TableHead className="px-3">Источник</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Цена реализации</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="px-3 text-end">Продано</TableHead>
            <TableHead className="w-10 px-3" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {products.map((product) => (
            <TableRow
              key={productKey(product)}
              tabIndex={0}
              onClick={() => onOpen(product)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onOpen(product);
                }
              }}
              className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none"
            >
              <TableCell className="px-4 py-2.5">
                <p className="font-medium">{product.name}</p>
                <p className="text-muted-foreground text-xs">{product.sku || "без артикула"}</p>
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <Badge variant="outline">{PRODUCT_SOURCE_LABELS[product.source]}</Badge>
                {product.supplierName ? (
                  <p className="mt-1 max-w-40 truncate text-muted-foreground text-xs">{product.supplierName}</p>
                ) : null}
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end tabular-nums">
                {product.purchasePrice === null ? "—" : money(product.purchasePrice)}
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end tabular-nums">
                {product.retailPrice === null ? "—" : money(product.retailPrice)}
              </TableCell>
              <TableCell className={`px-3 py-2.5 text-end ${stockClass(product.stock)}`}>
                {integer(product.stock)}
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end text-muted-foreground tabular-nums">
                {integer(product.sold)}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <span className="sr-only">Всего {products.length} позиций</span>
    </div>
  );
}
