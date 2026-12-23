import { useState } from "react";

import { ShoppingCart } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { money, shortDate } from "@/features/products/model/format";
import { useStoreDraftsStore } from "@/features/store-orders/model/store";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";
import { integer } from "@/features/store-portal/domain/format";

import type { StoreMarkup } from "../domain/markup";
import { priceWithMarkup } from "../domain/markup";
import { productDetailsOf } from "../model/product-details";
import { availableForOrder, type StoreProductRow } from "../model/products";
import { ProductOffersTable } from "./product-offers-list";
import { rowToOrderItem } from "./product-order";
import { ProductIdentity, ProductSummary, ProductSuppliers } from "./product-sheet-sections";

/** One product in a side sheet: every supplier's offer, the full identity and adding it to a purchase order. */
export function ProductSheet({
  row,
  allRows,
  markup,
  onClose,
}: {
  row: StoreProductRow | null;
  allRows: StoreProductRow[];
  markup: StoreMarkup;
  onClose: () => void;
}) {
  const details = row === null ? null : productDetailsOf(allRows, row);

  return (
    <Sheet open={row !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="data-[side=right]:w-full data-[side=right]:sm:max-w-4xl h-full gap-0 overflow-y-auto">
        {row && details ? (
          <>
            <SheetHeader className="gap-2 border-b p-5 pe-12">
              <SheetTitle className="text-xl leading-tight">{row.product.name}</SheetTitle>
              <SheetDescription>
                {CATEGORY_LABELS[row.product.category]} · {row.product.brand} · обновлено{" "}
                {shortDate(row.product.updatedAt)}
              </SheetDescription>
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <ProductSummary row={row} details={details} markup={markup} />
              <ProductIdentity row={row} />
              <ProductOffersTable details={details} markup={markup} selectedId={row.best.id} />
              <ProductSuppliers details={details} />
            </div>

            <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 border-t bg-background p-4">
              <div className="min-w-0">
                <p className="truncate font-medium text-sm">{row.best.supplierName}</p>
                <p className="text-muted-foreground text-xs">
                  {row.best.sku ? `Артикул ${row.best.sku} · ` : ""}
                  {money(priceWithMarkup(row.price, markup))} с наценкой
                </p>
              </div>
              <ProductAddControls row={row} />
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

/** Quantity and price-aware add button for the sheet; the draft stays open behind it. */
function ProductAddControls({ row }: { row: StoreProductRow }) {
  const addItems = useStoreDraftsStore((state) => state.addItems);
  const [quantity, setQuantity] = useState(1);
  const total = row.price * quantity;
  const orderable = availableForOrder(row);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <QuantityStepper value={quantity} onChange={setQuantity} ariaLabel={row.product.name} />
      <Button
        type="button"
        disabled={!orderable}
        onClick={() => {
          addItems([rowToOrderItem(row, quantity)]).then(
            () => toast.success(`Добавлено ${integer(quantity)} шт. · ${row.best.supplierName}`),
            () => toast.error("Не удалось добавить в заказ"),
          );
        }}
      >
        <ShoppingCart />
        {orderable ? `В заказ · ${money(total)}` : "Нет в наличии"}
      </Button>
    </div>
  );
}
