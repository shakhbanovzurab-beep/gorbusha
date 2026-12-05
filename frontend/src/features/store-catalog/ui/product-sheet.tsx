import { useState } from "react";

import { MessageSquare, ShoppingCart } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { CATEGORY_LABELS, money, shortDate, stockLabel } from "@/features/products/ui/format";
import { ProductOffers } from "@/features/products/ui/product-offers";
import { useStoreOrdersStore } from "@/features/store-orders/model/store";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { StoreMarkup } from "../domain/markup";
import { priceWithMarkup } from "../domain/markup";
import { availableForOrder, type StoreProductRow } from "../model/products";
import { rowToOrderItem } from "./product-order";

/** One product in a side sheet: every supplier's offer, the supplier card and adding it to a purchase order. */
export function ProductSheet({
  row,
  markup,
  onClose,
}: {
  row: StoreProductRow | null;
  markup: StoreMarkup;
  onClose: () => void;
}) {
  return (
    <Sheet open={row !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-2xl">
        {row ? (
          <>
            <SheetHeader className="gap-2 border-b p-5 pe-12">
              <SheetTitle>{row.product.name}</SheetTitle>
              <SheetDescription>
                {CATEGORY_LABELS[row.product.category]} · {row.product.brand} · обновлено{" "}
                {shortDate(row.product.updatedAt)}
              </SheetDescription>
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border">
                {[
                  { key: "price", label: "Закупка", value: money(row.price) },
                  { key: "sale", label: "Цена с наценкой", value: money(priceWithMarkup(row.price, markup)) },
                  { key: "supplier", label: "Поставщик", value: row.best.supplierName },
                  { key: "offers", label: "Предложений", value: integer(row.product.offers.length) },
                  { key: "stock", label: "Остаток", value: stockLabel(row.stock) },
                ].map((cell) => (
                  <div key={cell.key} className="flex flex-col gap-0.5 bg-card px-3 py-2.5">
                    <dt className="text-muted-foreground text-xs">{cell.label}</dt>
                    <dd className="truncate font-semibold tabular-nums" title={cell.value}>
                      {cell.value}
                    </dd>
                  </div>
                ))}
              </dl>

              <section className="flex flex-col gap-2">
                <h3 className="font-medium text-sm">Предложения поставщиков</h3>
                <div className="overflow-x-auto">
                  <ProductOffers offers={row.product.offers} />
                </div>
              </section>

              <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-muted/30 p-4">
                <div className="min-w-0">
                  <h3 className="truncate font-medium text-sm">{row.best.supplierName}</h3>
                  <p className="text-muted-foreground text-xs">Поставщик товара</p>
                </div>
                <Button asChild variant="outline" size="sm">
                  <Link href={`/store/messages?chat=${row.best.supplierId}`}>
                    <MessageSquare />
                    Написать поставщику
                  </Link>
                </Button>
              </section>
            </div>

            <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 border-t bg-background p-4">
              <p className="text-muted-foreground text-xs">
                {row.supplierCount > 1
                  ? `Цена лучшая среди ${integer(row.supplierCount)} поставщиков`
                  : "Единственное предложение"}
              </p>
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
  const addItems = useStoreOrdersStore((state) => state.addItems);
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
