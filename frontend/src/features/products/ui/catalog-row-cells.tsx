import { cn } from "cn";

import { Badge } from "@/components/ui/badge";
import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { countryName } from "@/features/prices/domain/places";

import type { ColumnKey } from "./columns";
import { CATEGORY_LABELS, countryFlag, integer, money, shortDate } from "./format";

const SHOWN_COUNTRIES = 5;
const FEW_LEFT = 3;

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

/** Price with its range, the countries it is offered in, stock, SKU and the last update. */
export function CatalogRowCells({ row, columns }: { row: CatalogRow; columns: Record<ColumnKey, boolean> }) {
  const { product, stock } = row;
  const prices = product.offers.map((offer) => offer.price);
  const low = Math.min(...prices, product.best.price);
  const high = Math.max(...prices, product.best.price);
  const countries = [...new Set(product.offers.map((offer) => offer.country).filter((code) => code !== null))];

  return (
    <>
      <VirtualCell align="end">
        <div className="flex flex-col items-end gap-0.5">
          <span className="font-semibold text-sm tabular-nums">{money(product.best.price)}</span>
          {high > low ? (
            <span className="text-muted-foreground text-xs tabular-nums">
              {money(low)} – {money(high)}
            </span>
          ) : null}
        </div>
      </VirtualCell>
      {columns.offers ? (
        <VirtualCell>
          <div className="flex min-w-0 items-center gap-1.5">
            <span className="flex shrink-0 gap-0.5 text-base leading-none">
              {countries.slice(0, SHOWN_COUNTRIES).map((code) => (
                <span key={code} title={countryName(code)} role="img" aria-label={countryName(code)}>
                  {countryFlag(code)}
                </span>
              ))}
            </span>
            <span className="truncate text-muted-foreground text-xs tabular-nums">
              {countries.length > SHOWN_COUNTRIES ? `+${countries.length - SHOWN_COUNTRIES} · ` : ""}
              {integer(row.offersCount)} предл.
            </span>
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

function StockBadge({ stock }: { stock: number | null }) {
  if (stock === null) return <span className="text-muted-foreground text-sm">—</span>;
  const tone =
    stock === 0
      ? "bg-destructive/10 text-destructive"
      : stock <= FEW_LEFT
        ? "bg-amber-500/15 text-amber-700 dark:text-amber-400"
        : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400";
  return (
    <span className={cn("rounded-full px-2 py-0.5 font-medium text-xs tabular-nums", tone)}>
      {stock === 0 ? "нет" : `${integer(stock)} шт`}
    </span>
  );
}
