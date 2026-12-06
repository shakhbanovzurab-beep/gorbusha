import { ShoppingCart } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { VirtualCell, VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import { CATEGORY_LABELS, money, placeLabel, stockLabel } from "@/features/products/ui/format";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";
import { integer } from "@/features/store-portal/domain/format";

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
  {
    key: "select",
    header: <span className="sr-only">Выбор</span>,
    width: "40px",
  },
  { key: "product", header: "Товар", width: "auto" },
  { key: "supplier", header: "Поставщик", width: "18%" },
  { key: "purchase", header: "Закупка", width: "11%", align: "end" },
  { key: "sale", header: "Продажа", width: "11%", align: "end" },
  { key: "quantity", header: "Кол-во", width: "12%", align: "center" },
  { key: "stock", header: "Остаток", width: "10%", align: "end" },
  { key: "action", header: "", width: "14%" },
];

/** The market table: virtualized rows with quantity and "add to order" on the row itself. */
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
  const tracks = TRACKS.map((column) =>
    column.key === "select"
      ? {
          ...column,
          header: (
            <Checkbox
              checked={allSelected}
              onCheckedChange={(checked) => onToggleAll(checked === true)}
              aria-label="Выбрать все товары"
            />
          ),
        }
      : column,
  );

  return (
    <VirtualTable
      rows={rows}
      columns={tracks}
      rowKey={(row) => row.rowKey}
      ariaLabel="Товары рынка"
      estimateSize={48}
      onRowClick={onOpen}
      rowClassName={(row) => (selected.has(row.rowKey) ? "bg-muted/40" : undefined)}
      renderCells={(row) => {
        const quantity = quantities[row.rowKey] ?? 1;
        const isSelected = selected.has(row.rowKey);
        const orderable = availableForOrder(row);
        return (
          <>
            <VirtualCell>
              <Checkbox
                checked={isSelected}
                onCheckedChange={(checked) => onToggle(row.rowKey, checked === true)}
                aria-label={`Выбрать ${row.product.name}`}
                disabled={!orderable}
              />
            </VirtualCell>
            <VirtualCell>
              <div className="flex min-w-0 items-baseline gap-1.5">
                <span className="min-w-0 truncate font-medium text-sm">{row.product.name}</span>
                <span className="hidden min-w-0 truncate text-muted-foreground text-xs 2xl:inline">
                  {CATEGORY_LABELS[row.product.category]} · {row.product.brand} · {integer(row.offersCount)} предл.
                </span>
              </div>
            </VirtualCell>
            <VirtualCell>
              <div className="flex min-w-0 items-baseline gap-1.5">
                <span className="min-w-0 truncate text-sm">{row.best.supplierName}</span>
                <span className="min-w-0 truncate text-muted-foreground text-xs">{placeLabel(row.best)}</span>
              </div>
            </VirtualCell>
            <VirtualCell align="end">
              <div className="flex items-center justify-end gap-1.5">
                <span className="font-medium text-sm tabular-nums">{money(row.price)}</span>
                {row.supplierCount > 1 ? (
                  <Badge variant="secondary" className="h-5 px-1.5 font-normal text-[11px]">
                    лучшая из {integer(row.supplierCount)}
                  </Badge>
                ) : null}
              </div>
            </VirtualCell>
            <VirtualCell align="end">
              <span className="font-medium tabular-nums">{money(row.salePrice)}</span>
            </VirtualCell>
            <VirtualCell align="center">
              <QuantityStepper
                value={quantity}
                onChange={(next) => onQuantity(row.rowKey, next)}
                ariaLabel={row.product.name}
              />
            </VirtualCell>
            <VirtualCell align="end">
              <span className={row.stock === 0 ? "text-destructive" : undefined}>{stockLabel(row.stock)}</span>
            </VirtualCell>
            <VirtualCell>
              <Button
                type="button"
                size="sm"
                className="w-full"
                onClick={() => onAdd(row, quantity)}
                disabled={!orderable}
                aria-label={`Добавить ${row.product.name} в заказ`}
              >
                <ShoppingCart />
                <span className="hidden xl:inline">{orderable ? "В заказ" : "Нет в наличии"}</span>
              </Button>
            </VirtualCell>
          </>
        );
      }}
    />
  );
}
