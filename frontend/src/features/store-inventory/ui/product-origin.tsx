import { Badge } from "@/components/ui/badge";
import { integer } from "@/features/store-portal/domain/format";

import { PRODUCT_SOURCE_LABELS, type StoreProduct } from "../domain/product";
import { stockParts } from "../domain/supply";

const stockClass = (stock: number) => {
  if (stock < 0) return "font-medium text-destructive tabular-nums";
  if (stock === 0) return "text-muted-foreground tabular-nums";
  return "font-medium text-emerald-700 tabular-nums dark:text-emerald-400";
};

/** Откуда товар: закупка, ручной или от поставщика; у объединённого — оба источника. */
export function ProductOrigin({ product }: { product: StoreProduct }) {
  const merged = product.source !== "supply" && product.supply?.broadcast === true;
  const supplier = merged ? product.supply?.supplierName : product.supplierName;
  return (
    <span className="flex min-w-0 flex-wrap items-center gap-1.5">
      <Badge variant="outline">{PRODUCT_SOURCE_LABELS[product.source]}</Badge>
      {merged ? <Badge variant="secondary">+ поставщик</Badge> : null}
      {supplier ? <span className="max-w-40 truncate text-muted-foreground text-xs">{supplier}</span> : null}
    </span>
  );
}

/** Остаток строки; у объединённой видно, сколько своих и сколько у поставщика. */
export function ProductStock({ product }: { product: StoreProduct }) {
  const parts = stockParts(product.supply);
  return (
    <span className="flex flex-col">
      <span className={stockClass(product.stock)}>{integer(product.stock)}</span>
      {parts ? (
        <span className="whitespace-nowrap font-normal text-muted-foreground text-xs tabular-nums">
          {integer(parts.own)} своих + {integer(parts.supplier)} у поставщика
        </span>
      ) : null}
    </span>
  );
}
