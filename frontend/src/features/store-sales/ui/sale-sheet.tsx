import { Sheet, SheetContent } from "@/components/ui/sheet";
import { integer, itemsLabel, money } from "@/features/store-portal/domain/format";

import type { SaleStatus, StoreSale } from "../domain/sale";
import { SaleBuyerContacts } from "./sale-buyer-contacts";
import { SaleMoney } from "./sale-money";
import { SaleHeader } from "./sale-sheet-header";
import { SaleStatusActions } from "./sale-status-actions";

/** Детали продажи: покупатель, канал, состав и деньги. */
export function SaleSheet({
  sale,
  onOpenChange,
  onStatusChange,
  onDelete,
}: {
  sale: StoreSale | null;
  onOpenChange: (open: boolean) => void;
  onStatusChange: (status: SaleStatus, reason: string) => Promise<boolean>;
  onDelete: () => Promise<boolean>;
}) {
  return (
    <Sheet open={sale !== null} onOpenChange={onOpenChange}>
      <SheetContent
        showCloseButton={false}
        className="gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-4xl"
      >
        {sale ? (
          <>
            <SaleHeader sale={sale} />

            <div className="flex flex-col gap-5 p-4 sm:gap-6 sm:p-5">
              <SaleMoney sale={sale} />

              <SaleBuyerContacts sale={sale} />

              <section className="flex flex-col gap-2">
                <h3 className="font-medium text-sm">Состав · {itemsLabel(sale.items.length)}</h3>
                <ul className="flex flex-col divide-y rounded-xl border">
                  {sale.items.map((item) => (
                    <li key={item.sku} className="flex items-start justify-between gap-4 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="font-medium text-sm">{item.name}</p>
                        <p className="text-muted-foreground text-xs tabular-nums">
                          {item.sku} ·{" "}
                          <span className="whitespace-nowrap">
                            {integer(item.quantity)} × {money(item.price)}
                          </span>
                        </p>
                      </div>
                      <p className="shrink-0 font-medium text-sm tabular-nums">{money(item.quantity * item.price)}</p>
                    </li>
                  ))}
                </ul>
              </section>

              <SaleStatusActions sale={sale} onStatusChange={onStatusChange} onDelete={onDelete} />
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
