"use client";

import { type ReactNode, useEffect, useState } from "react";

import { useInfiniteQuery } from "@tanstack/react-query";
import { Receipt, Send } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useOpenSettings } from "@/features/settings/model/dialog-store";
import { compactMoney, integer } from "@/features/store-portal/domain/format";
import { useLiveRefresh } from "@/hooks/use-live-refresh";

import {
  DEFAULT_SALE_FILTERS,
  type SaleFilters,
  type SaleStatus,
  type SaleTotals,
  type StoreSale,
} from "../domain/sale";
import { changeSaleStatus, loadSales, removeSale } from "../model/sales";
import { ManualSaleDialog } from "./manual-sale-dialog";
import { SaleSheet } from "./sale-sheet";
import { SalesStats } from "./sales-stats";
import { SalesTable } from "./sales-table";
import { SalesToolbar } from "./sales-toolbar";

const EMPTY_TOTALS: SaleTotals = {
  paidCount: 0,
  revenue: 0,
  average: 0,
  margin: 0,
  pendingCount: 0,
  refundedCount: 0,
  telegramCount: 0,
  telegramRevenue: 0,
  telegramShare: 0,
};

/** Продажи магазина: выручка по каналам, включая продажи через Telegram-бота. */
export function SalesScreen() {
  const [filters, setFilters] = useState<SaleFilters>(DEFAULT_SALE_FILTERS);
  const [appliedQuery, setAppliedQuery] = useState(filters.query);
  const [selected, setSelected] = useState<StoreSale | null>(null);
  const [adding, setAdding] = useState(false);
  const openSettings = useOpenSettings();

  useEffect(() => {
    const timer = setTimeout(() => setAppliedQuery(filters.query), 250);
    return () => clearTimeout(timer);
  }, [filters.query]);

  const sales = useInfiniteQuery({
    queryKey: ["store-sales", filters.period, appliedQuery],
    queryFn: ({ pageParam }) => loadSales({ period: filters.period, query: appliedQuery, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
  useLiveRefresh(() => sales.refetch());

  const items = sales.data?.pages.flatMap((page) => page.items) ?? [];
  const totals = sales.data?.pages[0]?.totals ?? EMPTY_TOTALS;
  const botUsername = items.find((sale) => sale.botUsername)?.botUsername;

  const updateStatus = (sale: StoreSale, status: SaleStatus, reason: string) =>
    changeSaleStatus(sale.id, status, reason)
      .then((updated) => {
        setSelected(updated);
        toast.success(status === "refunded" ? "Возврат оформлен" : "Статус продажи обновлён");
        void sales.refetch();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось изменить статус", { description: String(error) });
        return false;
      });

  const remove = (sale: StoreSale) =>
    removeSale(sale.id)
      .then(() => {
        setSelected(null);
        toast.success("Продажа удалена");
        void sales.refetch();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось удалить продажу", { description: String(error) });
        return false;
      });

  let content: ReactNode;
  if (sales.isPending) {
    content = (
      <div className="rounded-xl border bg-card px-6 py-16 text-center text-muted-foreground text-sm">
        Загружаем продажи…
      </div>
    );
  } else if (sales.isError) {
    content = (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <p className="font-medium">Не удалось загрузить продажи</p>
        <Button type="button" variant="outline" onClick={() => void sales.refetch()}>
          Повторить
        </Button>
      </div>
    );
  } else if (items.length === 0) {
    content = (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <Receipt className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">Продаж не найдено</p>
          <p className="text-muted-foreground text-sm">Измените период или поисковый запрос.</p>
        </div>
      </div>
    );
  } else {
    content = <SalesTable sales={items} onOpen={setSelected} />;
  }

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Продажи</h1>

      <SalesStats totals={totals} />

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
        <SalesToolbar filters={filters} onChange={setFilters} onAdd={() => setAdding(true)} />

        {content}

        {sales.hasNextPage ? (
          <div className="flex justify-center">
            <Button
              type="button"
              variant="outline"
              onClick={() => void sales.fetchNextPage()}
              disabled={sales.isFetchingNextPage}
            >
              Показать ещё
            </Button>
          </div>
        ) : null}
      </div>

      <SaleSheet
        sale={selected}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        onStatusChange={(status, reason) =>
          selected ? updateStatus(selected, status, reason) : Promise.resolve(false)
        }
        onDelete={() => (selected ? remove(selected) : Promise.resolve(false))}
      />
      <ManualSaleDialog open={adding} onOpenChange={setAdding} onSaved={() => void sales.refetch()} />
    </div>
  );
}
