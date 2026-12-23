import { Badge } from "@/components/ui/badge";
import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { countryName } from "@/features/prices/domain/places";

import { CATEGORY_LABELS } from "../model/category-labels";
import { countryFlag, integer, money, shortDate } from "../model/format";
import type { ColumnKey } from "./columns";
import { StockBadge } from "./stock-badge";

const SHOWN_COUNTRIES = 5;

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
