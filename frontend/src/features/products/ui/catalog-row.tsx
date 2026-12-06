import { Checkbox } from "@/components/ui/checkbox";
import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CatalogRowCells, ProductIdentityCell } from "./catalog-row-cells";
import type { ColumnKey } from "./columns";
import { ProductOffers } from "./product-offers";

interface CatalogRowCellsProps {
  row: CatalogRow;
  index: number;
  open: boolean;
  selected: boolean;
  columns: Record<ColumnKey, boolean>;
  onToggle: (key: string, checked: boolean) => void;
  onExpand: (key: string) => void;
  onOpen: (key: string) => void;
}

/** One product's grid cells: selection, number, identity, price and the optional columns. */
export function CatalogRowMainCells({
  row,
  index,
  open,
  selected,
  columns,
  onToggle,
  onExpand,
  onOpen,
}: CatalogRowCellsProps) {
  const { product } = row;
  return (
    <>
      <VirtualCell>
        <Checkbox
          checked={selected}
          onCheckedChange={(checked) => onToggle(product.key, checked === true)}
          aria-label={`Выбрать ${product.name}`}
        />
      </VirtualCell>
      <VirtualCell align="end" className="text-muted-foreground text-xs tabular-nums">
        {index}
      </VirtualCell>
      <ProductIdentityCell
        product={product}
        showBrand={columns.brand}
        open={open}
        onExpand={() => onExpand(product.key)}
        onOpen={() => onOpen(product.key)}
      />
      <CatalogRowCells row={row} columns={columns} onExpand={() => onExpand(product.key)} />
    </>
  );
}

/** The offers of an expanded product; it becomes part of the measured virtual row. */
export function CatalogRowDetails({ row }: { row: CatalogRow }) {
  return (
    <div className="border-t bg-muted/20 p-3">
      <ProductOffers offers={row.product.offers} />
    </div>
  );
}
