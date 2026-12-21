"use client";

import { RowActionsDropdown } from "@/components/row-actions-dropdown";
import { Checkbox } from "@/components/ui/checkbox";
import { itemsLabel, moment, money } from "@/features/store-portal/domain/format";
import { selectionState } from "@/hooks/use-row-selection";

import { SALE_STATUS_LABELS, SALE_STATUS_STYLE, type StoreSale, saleTotal } from "../domain/sale";
import { loadSaleInvoice } from "../model/sales";
import { ChannelBadge } from "./channel-badge";

type SalesCardsProps = {
  sales: StoreSale[];
  selected: Set<string>;
  onOpen: (sale: StoreSale) => void;
  onDelete: (sale: StoreSale) => void;
  onToggle: (sale: StoreSale, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
};

/** Продажи магазина карточками на телефоне и планшете. */
export function SalesCards({ sales, selected, onOpen, onDelete, onToggle, onToggleAll }: SalesCardsProps) {
  const allSelected = sales.length > 0 && sales.every((sale) => selected.has(sale.id));
  const someSelected = sales.some((sale) => selected.has(sale.id));

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-3 rounded-xl border bg-card px-3 py-2">
        <span className="flex items-center gap-2 text-sm">
          <Checkbox
            checked={selectionState(allSelected, someSelected)}
            onCheckedChange={(value) => onToggleAll(value === true)}
            aria-label="Выбрать все продажи"
          />
          Выбрать все
        </span>
        <span className="text-muted-foreground text-xs tabular-nums">{sales.length} продаж</span>
      </div>

      <ul className="flex flex-col gap-2">
        {sales.map((sale) => (
          <li
            key={sale.id}
            data-selected={selected.has(sale.id)}
            className="rounded-xl border bg-card p-3 data-[selected=true]:bg-muted/30"
          >
            <div className="flex items-start gap-2.5">
              <Checkbox
                checked={selected.has(sale.id)}
                onCheckedChange={(value) => onToggle(sale, value === true)}
                aria-label={`Выбрать продажу ${sale.number}`}
                className="mt-1 shrink-0"
              />
              <button
                type="button"
                onClick={() => onOpen(sale)}
                className="min-w-0 flex-1 text-start focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                <span className="flex flex-wrap items-start justify-between gap-2">
                  <span>
                    <span className="block whitespace-nowrap font-medium tabular-nums">{sale.number}</span>
                    <span className="block text-muted-foreground text-xs">{moment(sale.at)}</span>
                  </span>
                  <span
                    className={`inline-flex shrink-0 rounded-md border px-1.5 py-0.5 text-xs ${SALE_STATUS_STYLE[sale.status]}`}
                  >
                    {SALE_STATUS_LABELS[sale.status]}
                  </span>
                </span>
                <span className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-sm">{sale.customer}</span>
                    {sale.manager ? (
                      <span className="block truncate text-muted-foreground text-xs">продавец {sale.manager}</span>
                    ) : null}
                  </span>
                  <ChannelBadge channel={sale.channel} botUsername={sale.botUsername} />
                </span>
                <span className="mt-2 flex items-baseline justify-between gap-2 border-t pt-2">
                  <span className="truncate text-muted-foreground text-xs">
                    {itemsLabel(sale.items.length)} · {sale.items[0]?.name ?? "—"}
                  </span>
                  <span className="shrink-0 font-medium tabular-nums">{money(saleTotal(sale))}</span>
                </span>
              </button>
              <RowActionsDropdown
                actionsLabel={`Действия с продажей ${sale.number}`}
                openLabel="Открыть"
                onOpen={() => onOpen(sale)}
                pdf={{
                  load: (request) => loadSaleInvoice(sale.id, request),
                  label: "Накладная PDF",
                  copyLabel: "Скопировать ссылку на накладную",
                  errorMessage: "Не удалось открыть накладную",
                }}
                deleteLabel="Удалить продажу"
                onDelete={() => onDelete(sale)}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
