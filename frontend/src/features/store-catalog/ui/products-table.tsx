import { ShoppingCart } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { VirtualCell, VirtualTable, type VirtualTableColumn } from "@/components/virtual-table";
import { CATEGORY_LABELS, money, placeLabel, stockLabel } from "@/features/products/ui/format";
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
  { key: "sku", header: "Артикул", width: "95px" },
  { key: "name", header: "Название", width: "auto" },
  { key: "brand", header: "Бренд", width: "80px" },
  { key: "category", header: "Категория", width: "110px" },
  { key: "storage", header: "Память", width: "75px" },
  { key: "color", header: "Цвет", width: "80px" },
  { key: "country", header: "Страна", width: "100px" },
  { key: "supplier", header: "Поставщик", width: "120px" },
  { key: "purchase", header: "Закупка", width: "90px", align: "end" },
  { key: "sale", header: "Продажа", width: "90px", align: "end" },
  { key: "quantity", header: "Кол-во", width: "120px", align: "center" },
  { key: "stock", header: "Остаток", width: "120px", align: "end" },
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
      minWidth="1400px"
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
              <span className="truncate font-mono text-muted-foreground text-xs">{row.best.sku ?? "—"}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate font-medium text-sm">{row.product.name}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-sm">{row.product.brand}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-sm">{CATEGORY_LABELS[row.product.category]}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="text-muted-foreground text-sm">{storage || "—"}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-muted-foreground text-sm">{color || "—"}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-sm">{placeLabel(row.best)}</span>
            </VirtualCell>
            <VirtualCell>
              <span className="truncate text-sm">{row.best.supplierName}</span>
            </VirtualCell>
            <VirtualCell align="end">
              <span className="font-medium text-sm tabular-nums">{money(row.price)}</span>
            </VirtualCell>
            <VirtualCell align="end">
              <span className="font-medium text-sm tabular-nums">{money(row.salePrice)}</span>
            </VirtualCell>
            <VirtualCell align="center">
              <QuantityStepper
                compact
                value={quantity}
                onChange={(next) => onQuantity(row.rowKey, next)}
                ariaLabel={row.product.name}
              />
            </VirtualCell>
            <VirtualCell align="end">
              <span className="flex w-full items-center justify-end gap-2">
                <span className={row.stock === 0 ? "text-destructive text-sm" : "text-sm"}>
                  {stockLabel(row.stock)}
                </span>
                <Button
                  type="button"
                  size="icon-xs"
                  variant="outline"
                  onClick={() => onAdd(row, quantity)}
                  disabled={!orderable}
                  aria-label={`Добавить ${row.product.name} в заказ`}
                >
                  <ShoppingCart />
                </Button>
              </span>
            </VirtualCell>
          </>
        );
      }}
    />
  );
}
