import { integer, money } from "@/features/store-portal/domain/format";

import type { StoreProduct } from "../domain/product";

/** Сводка по товару: закуплено, продано, остаток и цена закупки. */
export function ProductSummary({ product }: { product: StoreProduct }) {
  return (
    <div className="grid grid-cols-2 gap-3 rounded-lg border bg-muted/30 p-3 text-sm">
      <div>
        <p className="text-muted-foreground text-xs">Закуплено</p>
        <p className="font-medium tabular-nums">{integer(product.purchased)}</p>
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Продано</p>
        <p className="font-medium tabular-nums">{integer(product.sold)}</p>
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Остаток</p>
        <p className="font-medium tabular-nums">{integer(product.stock)}</p>
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Закупка за единицу</p>
        <p className="font-medium tabular-nums">
          {product.purchasePrice === null ? "—" : money(product.purchasePrice)}
        </p>
      </div>
    </div>
  );
}
