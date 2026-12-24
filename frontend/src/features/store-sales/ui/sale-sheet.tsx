import { Sheet, SheetContent } from "@/components/ui/sheet";

import type { SaleStatus, StoreSale } from "../domain/sale";
import type { SaleLineDraft } from "../domain/sale-lines";
import { SaleBuyerContacts } from "./sale-buyer-contacts";
import { SaleItems } from "./sale-items";
import { SaleMoney } from "./sale-money";
import { SaleHeader } from "./sale-sheet-header";
import { SaleStatusActions } from "./sale-status-actions";

/** Детали продажи: покупатель, канал, состав и деньги. */
export function SaleSheet({
  sale,
  onOpenChange,
  onStatusChange,
  onItemsChange,
  onDelete,
}: {
  sale: StoreSale | null;
  onOpenChange: (open: boolean) => void;
  onStatusChange: (status: SaleStatus, reason: string) => Promise<boolean>;
  onItemsChange: (lines: SaleLineDraft[]) => Promise<boolean>;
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

              <SaleItems key={sale.id} sale={sale} onItemsChange={onItemsChange} />

              <SaleStatusActions sale={sale} onStatusChange={onStatusChange} onDelete={onDelete} />
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
