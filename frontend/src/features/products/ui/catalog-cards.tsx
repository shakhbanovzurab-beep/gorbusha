import { cn } from "cn";

import { Checkbox } from "@/components/ui/checkbox";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CATEGORY_LABELS, integer, money, placeLabel, shortDate, stockLabel } from "./format";

interface CatalogCardsProps {
  rows: CatalogRow[];
  selected: Set<string>;
  onToggle: (key: string, checked: boolean) => void;
  onOpen: (key: string) => void;
}

/** The catalogue on a narrow screen: one card per product instead of a wide table. */
export function CatalogCards({ rows, selected, onToggle, onOpen }: CatalogCardsProps) {
  return (
    <div className="flex flex-col gap-2 md:hidden">
      {rows.map((row) => {
        const { product, purchase, sale, margin, marginPercent, stock } = row;
        return (
          <div key={product.key} className="flex flex-col gap-2 rounded-xl border bg-card p-3">
            <div className="flex items-start gap-2">
              <Checkbox
                checked={selected.has(product.key)}
                onCheckedChange={(checked) => onToggle(product.key, checked === true)}
                aria-label={`Выбрать ${product.name}`}
                className="mt-0.5"
              />
              <button
                type="button"
                onClick={() => onOpen(product.key)}
                className="flex min-w-0 flex-1 flex-col gap-0.5 text-start"
              >
                <span className="truncate font-medium text-sm">{product.name}</span>
                <span className="truncate text-muted-foreground text-xs">
                  {CATEGORY_LABELS[product.category]} · {product.brand}
                </span>
              </button>
              <span className="shrink-0 rounded-md border px-1.5 py-0.5 text-muted-foreground text-xs">
                {integer(row.offersCount)}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 ps-7">
              <div className="flex flex-col">
                <span className="text-muted-foreground text-xs">Закупка</span>
                <span className="font-medium text-sm tabular-nums">{money(purchase)}</span>
                <span className="truncate text-muted-foreground text-xs">{placeLabel(product.best)}</span>
              </div>
              <div className="flex flex-col">
                <span className="text-muted-foreground text-xs">Продажа</span>
                <span className="font-medium text-sm tabular-nums">{money(sale)}</span>
                <span
                  className={cn(
                    "text-xs tabular-nums",
                    margin >= 0 ? "text-emerald-700 dark:text-emerald-400" : "text-destructive",
                  )}
                >
                  {margin >= 0 ? "+" : ""}
                  {money(margin)} · {marginPercent.toFixed(0)}%
                </span>
              </div>
            </div>
            <div className="flex items-center justify-between ps-7 text-muted-foreground text-xs">
              <span>Остаток: {stockLabel(stock)}</span>
              <span>{shortDate(product.updatedAt)}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
