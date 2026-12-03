"use client";

import { useEffect, useMemo, useState } from "react";

import { Receipt, Send } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useLiveRefresh } from "@/hooks/use-live-refresh";
import { useOpenSettings } from "@/features/settings/model/dialog-store";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import { loadSales } from "../model/sales";
import { EMPTY_SALE_FILTERS, filterSales, type SaleFilters, type StoreSale, saleTotals } from "../domain/sale";
import { SaleSheet } from "./sale-sheet";
import { SalesStats } from "./sales-stats";
import { SalesTable } from "./sales-table";
import { SalesToolbar } from "./sales-toolbar";

/** Продажи магазина: выручка по каналам, включая продажи через Telegram-бота. */
export function SalesScreen() {
  const [filters, setFilters] = useState<SaleFilters>(EMPTY_SALE_FILTERS);
  const [sales, setSales] = useState<StoreSale[]>([]);
  const [selected, setSelected] = useState<StoreSale | null>(null);
  const openSettings = useOpenSettings();

  useEffect(() => {
    void loadSales()
      .then(setSales)
      .catch((error: unknown) => toast.error("Не удалось загрузить продажи", { description: String(error) }));
  }, []);
  useLiveRefresh(() =>
    loadSales()
      .then(setSales)
      .catch(() => undefined),
  );

  const visible = useMemo(() => filterSales(sales, filters), [sales, filters]);
  const totals = useMemo(() => saleTotals(visible), [visible]);
  const botUsername = visible.find((sale) => sale.botUsername)?.botUsername;

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Продажи</h1>

      <SalesStats sales={visible} />

      {totals.telegramCount > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3">
          <div className="flex items-start gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted">
              <Send className="size-4" aria-hidden="true" />
            </span>
            <div className="flex flex-col gap-0.5">
              <p className="font-medium text-sm">Продажи из Telegram</p>
              <p className="text-muted-foreground text-sm">
                {botUsername ? `@${botUsername}` : "Telegram-бот"} принёс {integer(totals.telegramCount)} продаж на{" "}
                {compactMoney(totals.telegramRevenue)} за выбранный период.
              </p>
            </div>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={() => openSettings("api")}>
            Настроить бота
          </Button>
        </div>
      ) : null}

      <div className="flex flex-col gap-3">
        <SalesToolbar sales={sales} filters={filters} onChange={setFilters} found={visible.length} />

        {visible.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <Receipt className="size-8 text-muted-foreground" aria-hidden="true" />
            <div>
              <p className="font-medium">Продаж не найдено</p>
              <p className="text-muted-foreground text-sm">Измените период, канал или запрос.</p>
            </div>
            <Button type="button" variant="outline" onClick={() => setFilters(EMPTY_SALE_FILTERS)}>
              Сбросить фильтры
            </Button>
          </div>
        ) : (
          <SalesTable sales={visible} onOpen={setSelected} />
        )}
      </div>

      <SaleSheet sale={selected} onOpenChange={(open) => (open ? undefined : setSelected(null))} />
    </div>
  );
}
