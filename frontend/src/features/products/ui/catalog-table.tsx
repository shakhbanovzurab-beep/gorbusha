import { Checkbox } from "@/components/ui/checkbox";
import { VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { positionId } from "../model/catalog-positions";
import { CatalogRowMainCells } from "./catalog-row";
import type { ColumnKey } from "./columns";

interface CatalogTableProps {
  rows: CatalogRow[];
  selected: Set<string>;
  allSelected: boolean;
  onToggleAll: (checked: boolean) => void;
  onToggle: (key: string, checked: boolean) => void;
  columns: Record<ColumnKey, boolean>;
  onOpen: (key: string) => void;
}

/** The catalogue table: one flat virtualized row per position; a row opens the product's card. */
export function CatalogTable({
  rows,
  selected,
  allSelected,
  onToggleAll,
  onToggle,
  columns,
  onOpen,
}: CatalogTableProps) {
  const tracks: VirtualTableColumn[] = [
    {
      key: "select",
      header: (
        <Checkbox
          checked={allSelected}
          onCheckedChange={(checked) => onToggleAll(checked === true)}
          aria-label="Выбрать все"
        />
      ),
      width: "40px",
    },
    { key: "index", header: "#", width: "40px", align: "end" },
    { key: "product", header: "Товар", width: "minmax(280px, 1fr)" },
    { key: "price", header: "Цена", width: "150px", align: "end" },
    ...(columns.offers ? [{ key: "offers", header: "Страна", width: "170px" } as const] : []),
    ...(columns.stock ? [{ key: "stock", header: "Остаток", width: "100px", align: "end" } as const] : []),
    ...(columns.sku ? [{ key: "sku", header: "Артикул", width: "140px" } as const] : []),
    ...(columns.updated ? [{ key: "updated", header: "Обновлено", width: "100px" } as const] : []),
  ];

  return (
    <VirtualTable
      rows={rows}
      columns={tracks}
      rowKey={positionId}
      ariaLabel="Каталог товаров"
      estimateSize={58}
      onRowClick={(row) => onOpen(row.product.key)}
      rowClassName={(row) => (selected.has(positionId(row)) ? "bg-muted/40" : undefined)}
      renderCells={(row, index) => (
        <CatalogRowMainCells
          row={row}
          index={index + 1}
          selected={selected.has(positionId(row))}
          columns={columns}
          onToggle={onToggle}
        />
      )}
    />
  );
}
