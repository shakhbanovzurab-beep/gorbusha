import { Package } from "lucide-react";

import { PdfCopyLinkButton, PdfOpenButton } from "@/components/pdf-open-button";
import { SheetHeaderCard } from "@/components/sheet-header-card";
import { moment } from "@/features/store-portal/domain/format";

import type { StoreSale } from "../domain/sale";
import { loadSaleInvoice } from "../model/sales";
import { ChannelBadge } from "./channel-badge";
import { SaleStatusPill } from "./sale-status-pill";

/** The store sale sheet's top block: number, status, channel, buyer and sale time. */
export function SaleHeader({ sale }: { sale: StoreSale }) {
  return (
    <SheetHeaderCard
      icon={<Package />}
      title={`Продажа ${sale.number}`}
      meta={
        <>
          <span>{moment(sale.at)}</span>
          {sale.customer ? (
            <>
              <span aria-hidden="true" className="size-1 rounded-full bg-muted-foreground/50" />
              <span className="truncate font-medium text-foreground/80">{sale.customer}</span>
            </>
          ) : null}
          {sale.manager ? (
            <>
              <span aria-hidden="true" className="size-1 rounded-full bg-muted-foreground/50" />
              <span className="truncate">Менеджер: {sale.manager}</span>
            </>
          ) : null}
        </>
      }
      detail={
        <ChannelBadge
          channel={sale.channel}
          botUsername={sale.botUsername}
          className="gap-1.5 rounded-full px-2.5 py-1 text-xs"
        />
      }
      status={<SaleStatusPill status={sale.status} />}
      action={
        <div className="flex items-center gap-2">
          <PdfOpenButton
            load={(request) => loadSaleInvoice(sale.id, request)}
            label="Накладная PDF"
            errorMessage="Не удалось открыть накладную"
            className="h-10 rounded-xl border-foreground/15 bg-transparent px-4 hover:bg-muted/50 dark:border-foreground/15 dark:bg-transparent dark:hover:bg-muted/50"
          />
          <PdfCopyLinkButton
            load={(request) => loadSaleInvoice(sale.id, request)}
            label="Скопировать ссылку на накладную"
            errorMessage="Не удалось скопировать ссылку"
            className="size-10 rounded-xl border-foreground/15 bg-transparent hover:bg-muted/50 dark:border-foreground/15 dark:bg-transparent dark:hover:bg-muted/50"
          />
        </div>
      }
    />
  );
}
