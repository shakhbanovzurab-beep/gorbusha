import { ShoppingCart } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { VirtualCell, VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { money, placeLabel } from "@/features/products/model/format";
import { StockBadge } from "@/features/products/ui/stock-badge";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";

import { availableForOrder, type StoreProductRow } from "../model/products";

interface ProductsTableProps {
  rows: StoreProductRow[];
  selected: Set<string>;
  allSelected: boolean;
  quantities: Record<string, number>;
  onToggle: (key: string, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
  onQuantity: (key: string, quantity: number) => void;
  onAdd: (row: StoreProductRow, quantity: number) => void;
  onOpen: (row: StoreProductRow) => void;
}

const TRACKS: VirtualTableColumn[] = [
  { key: "index", header: "#", width: "72px", align: "end" },
  { key: "name", header: "Товар", width: "minmax(260px, 1fr)" },
  { key: "country", header: "Страна", width: "130px" },
  { key: "supplier", header: "Поставщик", width: "140px" },
  { key: "purchase", header: "Закупка", width: "104px", align: "end" },
  { key: "sale", header: "Продажа", width: "104px", align: "end" },
  { key: "stock", header: "Остаток", width: "92px", align: "end" },
  { key: "order", header: "Заказ", width: "176px", align: "end" },
];

/** The market table: one offer per row, the columns the store works in. */
export function ProductsTable({
  rows,
  selected,
  allSelected,
  quantities,
  onToggle,
  onToggleAll,
  onQuantity,
  onAdd,
  onOpen,
}: ProductsTableProps) {
  const columns = TRACKS.map((column) =>
    column.key === "index"
      ? {
          ...column,
          header: (
            <span className="flex items-center justify-end gap-2">
              <Checkbox
                checked={allSelected}
                onCheckedChange={(checked) => onToggleAll(checked === true)}
                aria-label="Выбрать все товары"
              />
              <span aria-hidden="true">#</span>
            </span>
          ),
        }
      : column,
  );

  return (
    <VirtualTable
      rows={rows}
      columns={columns}
      rowKey={(row) => row.rowKey}
      ariaLabel="Товары рынка"
      minWidth="1120px"
      estimateSize={58}
      onRowClick={onOpen}
      rowClassName={(row) => (selected.has(row.rowKey) ? "bg-muted/40" : undefined)}
      renderCells={(row, index) => {
        const quantity = quantities[row.rowKey] ?? 1;
        const orderable = availableForOrder(row);
        const storage = row.product.storage?.trim();
        const color = row.product.color?.trim();
        return (
          <>
            <VirtualCell align="end">
              <span className="flex items-center gap-2 text-muted-foreground text-xs tabular-nums">
                <Checkbox
                  checked={selected.has(row.rowKey)}
                  onCheckedChange={(checked) => onToggle(row.rowKey, checked === true)}
                  aria-label={`Выбрать ${row.product.name}`}
                  disabled={!orderable}
                />
                <span>{index + 1}</span>
              </span>
            </VirtualCell>
            <VirtualCell>
              <div className="flex min-w-0 flex-col gap-1">
                <span className="truncate font-medium text-sm">{row.product.name}</span>
                <span className="flex min-w-0 items-center gap-1.5 text-muted-foreground text-xs">
                  <span className="truncate">
                    {row.product.brand} · {CATEGORY_LABELS[row.product.category]}
                  </span>
                  {[storage, color].filter(Boolean).map((trait) => (
                    <Badge key={trait} variant="outline" className="h-5 shrink-0 px-1.5 font-normal text-[11px]">
                      {trait}
                    </Badge>
                  ))}
                </span>
              </div>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-sm">{placeLabel(row.best)}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-muted-foreground text-sm">{row.best.supplierName}</span>
            </VirtualCell>
            <VirtualCell align="end">
              <span className="text-muted-foreground text-sm tabular-nums">{money(row.price)}</span>
            </VirtualCell>
            <VirtualCell align="end">
              <span className="font-semibold text-sm tabular-nums">{money(row.salePrice)}</span>
            </VirtualCell>
            <VirtualCell align="end">
              <StockBadge stock={row.stock} />
            </VirtualCell>
            <VirtualCell align="end">
              {orderable ? (
                <span className="flex items-center justify-end gap-1.5">
                  <QuantityStepper
                    compact
                    value={quantity}
                    onChange={(next) => onQuantity(row.rowKey, next)}
                    ariaLabel={row.product.name}
                  />
                  <Button
                    type="button"
                    size="icon-sm"
                    onClick={() => onAdd(row, quantity)}
                    aria-label={`Добавить в заказ: ${row.product.name}`}
                    title="Добавить в заказ"
                  >
                    <ShoppingCart aria-hidden="true" />
                  </Button>
                </span>
              ) : (
                <span className="text-muted-foreground text-xs">Нет в наличии</span>
              )}
            </VirtualCell>
          </>
        );
      }}
    />
  );
}
