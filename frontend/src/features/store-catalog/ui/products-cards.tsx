import { cn } from "cn";
import { ShoppingCart } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { money, placeLabel } from "@/features/products/model/format";
import { StockBadge } from "@/features/products/ui/stock-badge";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";

import { availableForOrder, type StoreProductRow } from "../model/products";

interface ProductsCardsProps {
  rows: StoreProductRow[];
  selected: Set<string>;
  quantities: Record<string, number>;
  onToggle: (key: string, checked: boolean) => void;
  onQuantity: (key: string, quantity: number) => void;
  onAdd: (row: StoreProductRow, quantity: number) => void;
  onOpen: (row: StoreProductRow) => void;
}

/** The market on a narrow screen: quantity and add controls stay in the card, not behind a details screen. */
export function ProductsCards({ rows, selected, quantities, onToggle, onQuantity, onAdd, onOpen }: ProductsCardsProps) {
  return (
    <div className="flex flex-col gap-2">
      {rows.map((row) => {
        const quantity = quantities[row.rowKey] ?? 1;
        const isSelected = selected.has(row.rowKey);
        const orderable = availableForOrder(row);
        return (
          <div
            key={row.rowKey}
            className={cn(
              "flex flex-col gap-3 rounded-xl border bg-card p-3",
              isSelected && "border-foreground/30 bg-muted/30",
            )}
          >
            <div className="flex items-start gap-2">
              <Checkbox
                checked={isSelected}
                onCheckedChange={(checked) => onToggle(row.rowKey, checked === true)}
                aria-label={`Выбрать ${row.product.name}`}
                className="mt-0.5"
                disabled={!orderable}
              />
              <button
                type="button"
                onClick={() => onOpen(row)}
                className="flex min-w-0 flex-1 flex-col gap-0.5 text-start"
              >
                <span className="truncate font-medium text-sm">{row.product.name}</span>
                <span className="truncate text-muted-foreground text-xs">
                  {CATEGORY_LABELS[row.product.category]} · {row.product.brand}
                </span>
              </button>
              <span className="shrink-0 text-end">
                <span className="block font-semibold text-sm tabular-nums">{money(row.salePrice)}</span>
                <span className="block text-muted-foreground text-xs tabular-nums">закупка {money(row.price)}</span>
              </span>
            </div>

            <div className="flex items-center justify-between gap-2 ps-7 text-xs">
              <span className="min-w-0">
                <span className="block truncate">{row.best.supplierName}</span>
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  {placeLabel(row.best)} <StockBadge stock={row.stock} />
                </span>
              </span>
              <span className="shrink-0 text-muted-foreground">{row.supplierCount} пост.</span>
            </div>

            <div className="flex items-center justify-between gap-2 ps-7">
              <QuantityStepper
                value={quantity}
                onChange={(next) => onQuantity(row.rowKey, next)}
                ariaLabel={row.product.name}
                compact
              />
              <Button type="button" size="sm" onClick={() => onAdd(row, quantity)} disabled={!orderable}>
                <ShoppingCart />
                {orderable ? "В заказ" : "Нет в наличии"}
              </Button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
