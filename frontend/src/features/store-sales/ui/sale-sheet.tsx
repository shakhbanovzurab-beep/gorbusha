import { Send } from "lucide-react";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { integer, itemsLabel, moment, money, unitsLabel } from "@/features/store-portal/domain/format";

import {
  SALE_STATUS_LABELS,
  SALE_STATUS_STYLE,
  type SaleStatus,
  type StoreSale,
  saleCost,
  saleMargin,
  saleTotal,
  saleUnits,
} from "../domain/sale";
import { ChannelBadge } from "./channel-badge";
import { SaleBuyerContacts } from "./sale-buyer-contacts";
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
      <SheetContent className="gap-0 overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-3xl">
        {sale ? (
          <>
            <SheetHeader className="gap-3 border-b p-5 pe-12">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <SheetTitle>Продажа {sale.number}</SheetTitle>
                  <SheetDescription>
                    {moment(sale.at)} · {sale.customer}
                  </SheetDescription>
                </div>
                <span className={`shrink-0 rounded-md border px-1.5 py-0.5 text-xs ${SALE_STATUS_STYLE[sale.status]}`}>
                  {SALE_STATUS_LABELS[sale.status]}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <ChannelBadge channel={sale.channel} botUsername={sale.botUsername} />
                {sale.manager ? <span className="text-muted-foreground text-xs">продавец {sale.manager}</span> : null}
              </div>
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <div className="grid grid-cols-2 gap-4">
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Сумма продажи</span>
                  <span className="font-semibold text-xl tabular-nums">{money(saleTotal(sale))}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Маржа</span>
                  <span className="font-semibold text-xl tabular-nums">{money(saleMargin(sale))}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Закупка</span>
                  <span className="font-medium text-sm tabular-nums">{money(saleCost(sale))}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground text-xs">Товаров</span>
                  <span className="font-medium text-sm tabular-nums">
                    {integer(saleUnits(sale))} · {unitsLabel(saleUnits(sale))}
                  </span>
                </div>
              </div>

              <SaleBuyerContacts sale={sale} />

              <section className="flex flex-col gap-2">
                <h3 className="font-medium text-sm">Состав · {itemsLabel(sale.items.length)}</h3>
                <ul className="flex flex-col divide-y rounded-lg border">
                  {sale.items.map((item) => (
                    <li key={item.sku} className="flex items-start justify-between gap-4 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="font-medium text-sm">{item.name}</p>
                        <p className="text-muted-foreground text-xs tabular-nums">
                          {item.sku} · {integer(item.quantity)} × {money(item.price)}
                        </p>
                      </div>
                      <p className="shrink-0 font-medium text-sm tabular-nums">{money(item.quantity * item.price)}</p>
                    </li>
                  ))}
                </ul>
              </section>

              <SaleStatusActions sale={sale} onStatusChange={onStatusChange} onDelete={onDelete} />

              {sale.channel === "telegram" ? (
                <p className="flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-muted-foreground text-sm">
                  <Send className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  Продажа оформлена {sale.botUsername ? `ботом @${sale.botUsername}` : "Telegram-ботом"}. Оплата и
                  состав пришли из Telegram, заказ сохранён в магазине автоматически.
                </p>
              ) : null}
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
