import { Badge } from "@/components/ui/badge";
import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CATEGORY_LABELS } from "../model/category-labels";
import { integer, money, placeLabel, shortDate } from "../model/format";
import type { ColumnKey } from "./columns";
import { StockBadge } from "./stock-badge";

/** The product: its name, then brand, category, memory and colour as quiet labels. */
export function ProductIdentityCell({ product, showTraits }: { product: CatalogRow["product"]; showTraits: boolean }) {
  const traits = [product.storage, product.color].map((value) => value?.trim()).filter(Boolean);
  return (
    <VirtualCell>
      <div className="flex min-w-0 flex-col gap-1">
        <span className="truncate font-medium text-sm">{product.name}</span>
        {showTraits ? (
          <span className="flex min-w-0 items-center gap-1.5 text-muted-foreground text-xs">
            <span className="truncate">
              {product.brand} · {CATEGORY_LABELS[product.category]}
            </span>
            {traits.map((trait) => (
              <Badge key={trait} variant="outline" className="h-5 shrink-0 px-1.5 font-normal text-[11px]">
                {trait}
              </Badge>
            ))}
          </span>
        ) : null}
      </div>
    </VirtualCell>
  );
}

/** The position's own price, country, stock and SKU, and how many more offers the product has. */
export function CatalogRowCells({ row, columns }: { row: CatalogRow; columns: Record<ColumnKey, boolean> }) {
  const { product, stock } = row;

  return (
    <>
      <VirtualCell align="end">
        <span className="font-semibold text-sm tabular-nums">{money(product.best.price)}</span>
      </VirtualCell>
      {columns.offers ? (
        <VirtualCell>
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate text-sm">{placeLabel(product.best)}</span>
            {row.offersCount > 1 ? (
              <span className="truncate text-muted-foreground text-xs tabular-nums">
                ещё {integer(row.offersCount - 1)} предл.
              </span>
            ) : null}
          </div>
        </VirtualCell>
      ) : null}
      {columns.stock ? (
        <VirtualCell align="end">
          <StockBadge stock={stock} />
        </VirtualCell>
      ) : null}
      {columns.sku ? (
        <VirtualCell className="text-muted-foreground">
          <span className="truncate font-mono text-xs">{product.best.sku ?? "—"}</span>
        </VirtualCell>
      ) : null}
      {columns.updated ? (
        <VirtualCell className="text-muted-foreground text-sm">
          <span className="whitespace-nowrap">{shortDate(product.updatedAt)}</span>
        </VirtualCell>
      ) : null}
    </>
  );
}
