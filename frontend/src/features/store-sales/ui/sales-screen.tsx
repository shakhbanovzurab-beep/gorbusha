"use client";

import { useEffect, useState } from "react";

import { useInfiniteQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { Button } from "@/components/ui/button";
import { useOpenSettings } from "@/features/settings/model/dialog-store";
import { useLiveRefresh } from "@/hooks/use-live-refresh";

import {
  DEFAULT_SALE_FILTERS,
  type SaleFilters,
  type SaleStatus,
  type SaleTotals,
  type StoreSale,
} from "../domain/sale";
import { changeSaleStatus, loadSales, removeSale } from "../model/sales";
import { useStoreSalesBulk } from "../model/use-sales-bulk";
import { ManualSaleDialog } from "./manual-sale-dialog";
import { SaleSheet } from "./sale-sheet";
import { SalesBulkBar } from "./sales-bulk-bar";
import { SalesBulkDialog } from "./sales-bulk-dialog";
import { SalesResults, type SalesResultsStatus } from "./sales-results";
import { SalesStats } from "./sales-stats";
import { SalesTelegramBanner } from "./sales-telegram-banner";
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
  const [deleteTarget, setDeleteTarget] = useState<StoreSale | null>(null);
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
  const bulk = useStoreSalesBulk(items, () => void sales.refetch());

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

  let status: SalesResultsStatus = "ready";
  if (sales.isPending) status = "pending";
  else if (sales.isError) status = "error";
  else if (items.length === 0) status = "empty";

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Продажи</h1>

      <SalesStats totals={totals} />

      {totals.telegramCount > 0 ? (
        <SalesTelegramBanner totals={totals} botUsername={botUsername} onConfigure={() => openSettings("api")} />
      ) : null}

      <div className="flex flex-col gap-3">
        <SalesToolbar filters={filters} onChange={setFilters} onAdd={() => setAdding(true)} />

        <SalesResults
          status={status}
          sales={items}
          selected={bulk.selection.selectedKeys}
          onOpen={setSelected}
          onDelete={setDeleteTarget}
          onToggle={bulk.selection.toggle}
          onToggleAll={(checked) => bulk.selection.toggleAll(items, checked)}
          onRetry={() => void sales.refetch()}
        />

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

      {bulk.selectedVisible.length > 0 ? (
        <SalesBulkBar
          count={bulk.selectedVisible.length}
          pending={bulk.pending}
          onStatus={() => bulk.setStatusOpen(true)}
          onDelete={() => bulk.setDeleteOpen(true)}
          onClear={bulk.selection.clear}
        />
      ) : null}

      <SalesBulkDialog
        key={bulk.statusOpen ? "open" : "closed"}
        open={bulk.statusOpen}
        onOpenChange={bulk.setStatusOpen}
        onApply={bulk.applyStatus}
      />
      <DeleteConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => (open ? undefined : setDeleteTarget(null))}
        title={`Удалить продажу ${deleteTarget?.number ?? ""}?`}
        description="Она исчезнет из списка, выручки и аналитики. Действие необратимо."
        onConfirm={() => {
          if (!deleteTarget) return;
          const target = deleteTarget;
          setDeleteTarget(null);
          void remove(target);
        }}
      />
      <DeleteConfirmDialog
        open={bulk.deleteOpen}
        onOpenChange={bulk.setDeleteOpen}
        title="Удалить выбранные продажи?"
        description={`Будет удалено продаж: ${bulk.selectedVisible.length}. Они исчезнут из выручки и аналитики.`}
        pending={bulk.pending}
        onConfirm={bulk.removeSelected}
      />
      <SaleSheet
        sale={selected}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        onStatusChange={(saleStatus, reason) =>
          selected ? updateStatus(selected, saleStatus, reason) : Promise.resolve(false)
        }
        onDelete={() => (selected ? remove(selected) : Promise.resolve(false))}
      />
      <ManualSaleDialog open={adding} onOpenChange={setAdding} onSaved={() => void sales.refetch()} />
    </div>
  );
}
