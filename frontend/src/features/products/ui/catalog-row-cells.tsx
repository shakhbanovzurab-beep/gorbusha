import { cn } from "cn";
import { ChevronDown, ChevronRight } from "lucide-react";

import { TableCell } from "@/components/ui/table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import type { ColumnKey } from "./columns";
import { CATEGORY_LABELS, integer, markupLabel, money, placeLabel, shortDate, stockLabel } from "./format";

const SOURCE_LABELS = {
  product: "своя",
  category: "категория",
  supplier: "поставщик",
  all: "общая",
  none: "—",
} as const;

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

/** The best offer, markup, sale, margin, stock and update cells, each shown only when its column is on. */
export function CatalogRowCells({
  row,
  columns,
  onExpand,
}: {
  row: CatalogRow;
  columns: Record<ColumnKey, boolean>;
  onExpand: () => void;
}) {
  const { product, markup, sale, margin, marginPercent, stock } = row;

  return (
    <>
      <TableCell className="px-3">
        <div className="flex flex-col gap-0.5">
          <span className="font-medium text-sm tabular-nums">{money(product.best.price)}</span>
          <span className="truncate text-muted-foreground text-xs">
            {product.best.supplierName} · {placeLabel(product.best)}
          </span>
        </div>
      </TableCell>
      {columns.offers ? (
        <TableCell className="px-3 text-end">
          <button type="button" onClick={onExpand} className="tabular-nums hover:underline">
            {integer(product.offers.length)}
          </button>
        </TableCell>
      ) : null}
      {columns.markup ? (
        <TableCell className="px-3 text-end">
          <div className="flex flex-col items-end gap-0.5">
            <span className="font-medium text-sm tabular-nums">{markupLabel(markup.kind, markup.value)}</span>
            <span className="text-muted-foreground text-xs">{SOURCE_LABELS[markup.source]}</span>
          </div>
        </TableCell>
      ) : null}
      {columns.sale ? <TableCell className="px-3 text-end font-medium tabular-nums">{money(sale)}</TableCell> : null}
      {columns.margin ? (
        <TableCell
          className={cn("px-3 text-end", margin >= 0 ? "text-emerald-700 dark:text-emerald-400" : "text-destructive")}
        >
          <div className="flex flex-col items-end gap-0.5">
            <span className="font-medium text-sm tabular-nums">
              {margin >= 0 ? "+" : ""}
              {money(margin)}
            </span>
            <span className="text-muted-foreground text-xs tabular-nums">{marginPercent.toFixed(0)}%</span>
          </div>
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
