import { cn } from "cn";
import { ChevronDown, ChevronRight } from "lucide-react";

import { TableCell } from "@/components/ui/table";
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
    <TableCell className="px-3 py-3">
      <div className="flex items-start gap-1.5">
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
              {CATEGORY_LABELS[product.category]} · {product.brand}
            </span>
          ) : null}
        </div>
      </div>
    </TableCell>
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
      <TableCell className="px-3">
        <div className="flex flex-col gap-0.5">
          <span className="font-medium text-sm tabular-nums">{money(product.best.price)}</span>
          <span className="truncate text-muted-foreground text-xs">{placeLabel(product.best)}</span>
        </div>
      </TableCell>
      {columns.offers ? (
        <TableCell className="px-3 text-end">
          <button type="button" onClick={onExpand} className="tabular-nums hover:underline">
            {integer(row.offersCount)}
          </button>
        </TableCell>
      ) : null}
      {columns.stock ? (
        <TableCell className={cn("px-3 text-end tabular-nums", stock === 0 && "text-destructive")}>
          {stockLabel(stock)}
        </TableCell>
      ) : null}
      {columns.updated ? (
        <TableCell className="whitespace-nowrap px-3 text-muted-foreground">{shortDate(product.updatedAt)}</TableCell>
      ) : null}
    </>
  );
}
