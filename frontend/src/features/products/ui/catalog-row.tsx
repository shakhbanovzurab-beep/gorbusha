import { Checkbox } from "@/components/ui/checkbox";
import { VirtualCell } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { positionId } from "../model/catalog-positions";
import { CatalogRowCells, ProductIdentityCell } from "./catalog-row-cells";
import type { ColumnKey } from "./columns";

/** One position's cells: selection, number, the product and the optional columns. */
export function CatalogRowMainCells({
  row,
  index,
  selected,
  columns,
  onToggle,
}: {
  row: CatalogRow;
  index: number;
  selected: boolean;
  columns: Record<ColumnKey, boolean>;
  onToggle: (key: string, checked: boolean) => void;
}) {
  const { product } = row;
  return (
    <>
      <VirtualCell>
        <Checkbox
          checked={selected}
          onCheckedChange={(checked) => onToggle(positionId(row), checked === true)}
          aria-label={`Выбрать ${product.name}`}
        />
      </VirtualCell>
      <VirtualCell align="end" className="text-muted-foreground text-xs tabular-nums">
        {index}
      </VirtualCell>
      <ProductIdentityCell product={product} showTraits={columns.brand} />
      <CatalogRowCells row={row} columns={columns} />
    </>
  );
}
