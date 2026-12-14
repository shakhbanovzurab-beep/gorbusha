import { Checkbox } from "@/components/ui/checkbox";
import { VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CatalogRowDetails, CatalogRowMainCells } from "./catalog-row";
import type { ColumnKey } from "./columns";

interface CatalogTableProps {
  rows: CatalogRow[];
  selected: Set<string>;
  allSelected: boolean;
  onToggleAll: (checked: boolean) => void;
  onToggle: (key: string, checked: boolean) => void;
  expanded: Set<string>;
  onExpand: (key: string) => void;
  columns: Record<ColumnKey, boolean>;
  onOpen: (key: string) => void;
}

/** The catalogue table: virtualized rows, expandable into every supplier's offer. */
export function CatalogTable({
  rows,
  selected,
  allSelected,
  onToggleAll,
  onToggle,
  expanded,
  onExpand,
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
    { key: "product", header: "Товар", width: "auto" },
    { key: "price", header: "Закупка", width: "13%" },
    ...(columns.sale ? [{ key: "sale", header: "Продажа", width: "12%" } as const] : []),
    ...(columns.offers ? [{ key: "offers", header: "Предложений", width: "9%", align: "end" } as const] : []),
    ...(columns.stock ? [{ key: "stock", header: "Остаток", width: "8%", align: "end" } as const] : []),
    ...(columns.sku ? [{ key: "sku", header: "Артикул", width: "12%" } as const] : []),
    ...(columns.updated ? [{ key: "updated", header: "Обновлено", width: "10%", align: "start" } as const] : []),
  ];

  return (
    <VirtualTable
      rows={rows}
      columns={tracks}
      rowKey={(row) => row.product.key}
      ariaLabel="Каталог товаров"
      expanded={(row) => expanded.has(row.product.key)}
      rowClassName={(row) => (selected.has(row.product.key) ? "bg-muted/40" : undefined)}
      renderCells={(row, index) => (
        <CatalogRowMainCells
          row={row}
          index={index + 1}
          open={expanded.has(row.product.key)}
          selected={selected.has(row.product.key)}
          columns={columns}
          onToggle={onToggle}
          onExpand={onExpand}
          onOpen={onOpen}
        />
      )}
      renderDetails={(row) => <CatalogRowDetails row={row} />}
    />
  );
}
