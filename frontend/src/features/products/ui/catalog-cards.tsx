import { Checkbox } from "@/components/ui/checkbox";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { positionId } from "../model/catalog-positions";
import { CATEGORY_LABELS } from "../model/category-labels";
import { integer, money, placeLabel, shortDate, stockLabel } from "../model/format";

interface CatalogCardsProps {
  rows: CatalogRow[];
  selected: Set<string>;
  onToggle: (key: string, checked: boolean) => void;
  onOpen: (key: string) => void;
}

/** The catalogue on a narrow screen: one card per position instead of a wide table. */
export function CatalogCards({ rows, selected, onToggle, onOpen }: CatalogCardsProps) {
  return (
    <div className="flex flex-col gap-2">
      {rows.map((row) => {
        const { product, purchase, stock } = row;
        const id = positionId(row);
        return (
          <div key={id} className="flex flex-col gap-2 rounded-xl border bg-card p-3">
            <div className="flex items-start gap-2">
              <Checkbox
                checked={selected.has(id)}
                onCheckedChange={(checked) => onToggle(id, checked === true)}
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
              {row.offersCount > 1 ? (
                <span className="shrink-0 rounded-md border px-1.5 py-0.5 text-muted-foreground text-xs">
                  ещё {integer(row.offersCount - 1)} предл.
                </span>
              ) : null}
            </div>
            <div className="flex flex-col gap-0.5 ps-7">
              <span className="text-muted-foreground text-xs">Цена</span>
              <span className="font-medium text-sm tabular-nums">{money(purchase)}</span>
              <span className="truncate text-muted-foreground text-xs">
                {placeLabel(product.best)}
                {product.best.sku ? ` · ${product.best.sku}` : ""}
              </span>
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
