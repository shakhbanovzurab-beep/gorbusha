import { ChevronRight } from "lucide-react";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { itemsLabel, moment, money } from "@/features/store-portal/domain/format";

import { SALE_STATUS_LABELS, SALE_STATUS_STYLE, type StoreSale, saleTotal } from "../domain/sale";
import { ChannelBadge } from "./channel-badge";

/** Продажи магазина: одна строка на заказ покупателя, открывается в боковой панели. */
export function SalesTable({ sales, onOpen }: { sales: StoreSale[]; onOpen: (sale: StoreSale) => void }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table className="min-w-[820px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-4 text-start">Продажа</TableHead>
            <TableHead className="px-3 text-start">Покупатель</TableHead>
            <TableHead className="px-3 text-start">Канал</TableHead>
            <TableHead className="px-3 text-start">Состав</TableHead>
            <TableHead className="px-3 text-end">Сумма</TableHead>
            <TableHead className="px-3 text-start">Статус</TableHead>
            <TableHead className="w-10 px-3" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {sales.map((sale) => (
            <TableRow
              key={sale.id}
              tabIndex={0}
              onClick={() => onOpen(sale)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onOpen(sale);
                }
              }}
              className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none"
            >
              <TableCell className="px-4 py-2.5">
                <p className="font-medium tabular-nums">{sale.number}</p>
                <p className="text-muted-foreground text-xs">{moment(sale.at)}</p>
              </TableCell>
              <TableCell className="max-w-44 px-3 py-2.5">
                <p className="truncate font-medium">{sale.customer}</p>
                {sale.manager ? <p className="text-muted-foreground text-xs">продавец {sale.manager}</p> : null}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChannelBadge channel={sale.channel} botUsername={sale.botUsername} />
              </TableCell>
              <TableCell className="max-w-56 px-3 py-2.5">
                <p className="text-sm">{itemsLabel(sale.items.length)}</p>
                <p className="truncate text-muted-foreground text-xs" title={sale.items[0]?.name}>
                  {sale.items[0]?.name}
                  {sale.items.length > 1 ? ` и ещё ${sale.items.length - 1}` : ""}
                </p>
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end font-medium tabular-nums">{money(saleTotal(sale))}</TableCell>
              <TableCell className="px-3 py-2.5">
                <span
                  className={`inline-flex rounded-md border px-1.5 py-0.5 text-xs ${SALE_STATUS_STYLE[sale.status]}`}
                >
                  {SALE_STATUS_LABELS[sale.status]}
                </span>
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
