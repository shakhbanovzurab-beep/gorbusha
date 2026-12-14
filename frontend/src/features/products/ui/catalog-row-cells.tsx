import { cn } from "cn";
import { ChevronDown, ChevronRight } from "lucide-react";

import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import type { ColumnKey } from "./columns";
import { CATEGORY_LABELS, integer, money, placeLabel, shortDate, stockLabel } from "./format";

/** The product name, its category and brand, with the button that opens the supplier offers. */
export function ProductIdentityCell({
  product,
  showBrand,
  open,
  onExpand,
  onOpen,
}: {
  product: CatalogRow["product"];
  showBrand: boolean;
  open: boolean;
  onExpand: () => void;
  onOpen: () => void;
}) {
  return (
    <VirtualCell>
      <div className="flex min-w-0 items-start gap-1.5">
        <button
          type="button"
          onClick={onExpand}
          aria-expanded={open}
          aria-label={open ? "Скрыть предложения" : "Показать предложения"}
          className="mt-0.5 rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          {open ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
        </button>
        <div className="flex min-w-0 flex-col gap-0.5">
          <button
            type="button"
            onClick={onOpen}
            className="max-w-full truncate text-start font-medium text-sm hover:underline"
          >
            {product.name}
          </button>
          {showBrand ? (
            <span className="truncate text-muted-foreground text-xs">
              {[CATEGORY_LABELS[product.category], product.brand, product.storage, product.color]
                .filter(Boolean)
                .join(" · ")}
            </span>
          ) : null}
        </div>
      </div>
    </VirtualCell>
  );
}

/** The best price, offers, stock and update cells, each shown only when its column is on. */
export function CatalogRowCells({
  row,
  columns,
  onExpand,
}: {
  row: CatalogRow;
  columns: Record<ColumnKey, boolean>;
  onExpand: () => void;
}) {
  const { product, stock } = row;

  return (
    <>
      <VirtualCell>
        <div className="flex flex-col gap-0.5">
          <span className="font-medium text-sm tabular-nums">{money(product.best.price)}</span>
          <span className="truncate text-muted-foreground text-xs">{placeLabel(product.best)}</span>
        </div>
      </VirtualCell>
      {columns.sale ? (
        <VirtualCell>
          <div className="flex flex-col gap-0.5">
            <span className="font-medium text-sm tabular-nums">{money(row.sale)}</span>
            <span className="text-muted-foreground text-xs tabular-nums">
              наценка {Math.round(row.markupPercent)}% · {money(row.margin)}
            </span>
          </div>
        </VirtualCell>
      ) : null}
      {columns.offers ? (
        <VirtualCell align="end">
          <button type="button" onClick={onExpand} className="tabular-nums hover:underline">
            {integer(row.offersCount)}
          </button>
        </VirtualCell>
      ) : null}
      {columns.stock ? (
        <VirtualCell align="end" className={cn(stock === 0 && "text-destructive")}>
          <span className="tabular-nums">{stockLabel(stock)}</span>
        </VirtualCell>
      ) : null}
      {columns.sku ? (
        <VirtualCell className="text-muted-foreground">
          <span className="truncate font-mono text-xs">{product.best.sku ?? "—"}</span>
        </VirtualCell>
      ) : null}
      {columns.updated ? (
        <VirtualCell className="text-muted-foreground">
          <span className="whitespace-nowrap">{shortDate(product.updatedAt)}</span>
        </VirtualCell>
      ) : null}
    </>
  );
}
