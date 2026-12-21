import { ChevronRight } from "lucide-react";

import { PdfCopyLinkMenuItem, PdfOpenMenuItem } from "@/components/pdf-open-button";
import { RowContextMenu } from "@/components/row-context-menu";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { itemsLabel, moment, money } from "@/features/store-portal/domain/format";
import { useIsMobile } from "@/hooks/use-mobile";
import { selectionState } from "@/hooks/use-row-selection";

import { SALE_STATUS_LABELS, SALE_STATUS_STYLE, type StoreSale, saleTotal } from "../domain/sale";
import { loadSaleInvoice } from "../model/sales";
import { ChannelBadge } from "./channel-badge";
import { SalesCards } from "./sales-cards";

/** Продажи магазина: одна строка на заказ покупателя, открывается в боковой панели. */
export function SalesTable({
  sales,
  selected,
  onOpen,
  onDelete,
  onToggle,
  onToggleAll,
}: {
  sales: StoreSale[];
  selected: Set<string>;
  onOpen: (sale: StoreSale) => void;
  onDelete: (sale: StoreSale) => void;
  onToggle: (sale: StoreSale, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
}) {
  const mobile = useIsMobile();
  const allSelected = sales.length > 0 && sales.every((sale) => selected.has(sale.id));
  const someSelected = sales.some((sale) => selected.has(sale.id));
  if (mobile) {
    return (
      <SalesCards
        sales={sales}
        selected={selected}
        onOpen={onOpen}
        onDelete={onDelete}
        onToggle={onToggle}
        onToggleAll={onToggleAll}
      />
    );
  }
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table className="min-w-[860px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="w-10 px-3">
              <Checkbox
                checked={selectionState(allSelected, someSelected)}
                onCheckedChange={(value) => onToggleAll(value === true)}
                aria-label="Выбрать все продажи"
              />
            </TableHead>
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
            <RowContextMenu
              key={sale.id}
              onOpen={() => onOpen(sale)}
              onDelete={() => onDelete(sale)}
              deleteLabel="Удалить продажу"
              actions={
                <>
                  <PdfOpenMenuItem
                    load={(request) => loadSaleInvoice(sale.id, request)}
                    label="Накладная PDF"
                    errorMessage="Не удалось открыть накладную"
                  />
                  <PdfCopyLinkMenuItem
                    load={(request) => loadSaleInvoice(sale.id, request)}
                    label="Скопировать ссылку на накладную"
                    errorMessage="Не удалось скопировать ссылку"
                  />
                </>
              }
            >
              <TableRow
                data-selected={selected.has(sale.id)}
                tabIndex={0}
                onClick={() => onOpen(sale)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onOpen(sale);
                  }
                }}
                className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none data-[selected=true]:bg-muted/30"
              >
                <TableCell className="px-3 py-2.5" onClick={(event) => event.stopPropagation()}>
                  <Checkbox
                    checked={selected.has(sale.id)}
                    onCheckedChange={(value) => onToggle(sale, value === true)}
                    aria-label={`Выбрать продажу ${sale.number}`}
                  />
                </TableCell>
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
                <TableCell className="px-3 py-2.5 text-end font-medium tabular-nums">
                  {money(saleTotal(sale))}
                </TableCell>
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
            </RowContextMenu>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
