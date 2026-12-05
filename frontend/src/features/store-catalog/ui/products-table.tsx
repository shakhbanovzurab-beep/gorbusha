import { ShoppingCart } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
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

/** The market table: quantity and "add to order" sit right on the row, so no card has to be opened. */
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
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[940px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="w-10 px-3">
              <Checkbox
                checked={allSelected}
                onCheckedChange={(checked) => onToggleAll(checked === true)}
                aria-label="Выбрать все товары на странице"
              />
            </TableHead>
            <TableHead className="px-3 text-start">Товар</TableHead>
            <TableHead className="px-3 text-start">Поставщик</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Продажа</TableHead>
            <TableHead className="px-3 text-center">Кол-во</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="w-32 px-3" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const quantity = quantities[row.rowKey] ?? 1;
            const isSelected = selected.has(row.rowKey);
            const orderable = availableForOrder(row);
            return (
              <TableRow
                key={row.rowKey}
                tabIndex={0}
                onClick={() => onOpen(row)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onOpen(row);
                  }
                }}
                className={
                  isSelected
                    ? "cursor-pointer bg-muted/40 focus-visible:bg-muted/50 focus-visible:outline-none"
                    : "cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none"
                }
              >
                <TableCell className="px-3" onClick={(event) => event.stopPropagation()}>
                  <Checkbox
                    checked={isSelected}
                    onCheckedChange={(checked) => onToggle(row.rowKey, checked === true)}
                    aria-label={`Выбрать ${row.product.name}`}
                    disabled={!orderable}
                  />
                </TableCell>
                <TableCell className="max-w-80 px-3 py-3">
                  <p className="truncate font-medium text-sm">{row.product.name}</p>
                  <p className="truncate text-muted-foreground text-xs">
                    {CATEGORY_LABELS[row.product.category]} · {row.product.brand} · {integer(row.offersCount)} предл.
                  </p>
                </TableCell>
                <TableCell className="max-w-56 px-3 py-3">
                  <div className="flex flex-col gap-0.5">
                    <span className="truncate text-sm">{row.best.supplierName}</span>
                    <span className="truncate text-muted-foreground text-xs">{placeLabel(row.best)}</span>
                  </div>
                </TableCell>
                <TableCell className="px-3 py-3 text-end">
                  <div className="flex flex-col items-end gap-0.5">
                    <span className="font-medium text-sm tabular-nums">{money(row.price)}</span>
                    {row.supplierCount > 1 ? (
                      <Badge variant="secondary" className="h-5 px-1.5 font-normal text-[11px]">
                        лучшая из {integer(row.supplierCount)}
                      </Badge>
                    ) : null}
                  </div>
                </TableCell>
                <TableCell className="px-3 py-3 text-end font-medium tabular-nums">{money(row.salePrice)}</TableCell>
                <TableCell className="px-3 py-3 text-center">
                  <QuantityStepper
                    value={quantity}
                    onChange={(next) => onQuantity(row.rowKey, next)}
                    ariaLabel={row.product.name}
                  />
                </TableCell>
                <TableCell className="px-3 py-3 text-end tabular-nums">
                  <span className={row.stock === 0 ? "text-destructive" : undefined}>{stockLabel(row.stock)}</span>
                </TableCell>
                <TableCell className="px-3 py-3" onClick={(event) => event.stopPropagation()}>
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
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
