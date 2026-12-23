"use client";

import { useEffect, useMemo, useState } from "react";

import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { OrdersListEmpty, OrdersListMore } from "@/components/orders-list-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { LIVE_FALLBACK_MS, useLiveData } from "@/hooks/use-live-data";
import { useRouter } from "@/lib/navigation";

import {
  itemSupplierId,
  matchesStoreOrderQuery,
  STORE_ORDER_STATUS_LABELS,
  type StoreOrder,
  type StoreOrderFilter,
  type StoreOrderStatus,
  sortStoreOrderResults,
} from "../domain/order";
import { movePurchase, usePurchases, usePurchasesSummary, useRefreshPurchases } from "../model/orders";
import { useStoreDraftsStore } from "../model/store";
import { useStoreOrdersBulk } from "../model/use-orders-bulk";
import { OrderDraftSheet } from "./order-draft-sheet";
import { OrderSheet } from "./order-sheet";
import { StoreOrdersBulkBar } from "./orders-bulk-bar";
import { StoreOrdersBulkDialog } from "./orders-bulk-dialog";
import { OrdersStats } from "./orders-stats";
import { OrdersTable } from "./orders-table";
import { OrdersToolbar } from "./orders-toolbar";

/** The shop's purchase orders: supplier orders, drafts collected from the market, and their route to receipt. */
export function OrdersScreen() {
  const drafts = useStoreDraftsStore((state) => state.drafts);
  const selectDraft = useStoreDraftsStore((state) => state.selectDraft);
  const loadDrafts = useStoreDraftsStore((state) => state.load);
  const router = useRouter();

  const [filter, setFilter] = useState<StoreOrderFilter>("all");
  const [query, setQuery] = useState("");
  const [supplier, setSupplier] = useState<string | null>(null);
  const [opened, setOpened] = useState<StoreOrder | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<StoreOrder | null>(null);

  useEffect(() => {
    void loadDrafts().catch((error: unknown) =>
      toast.error("Не удалось загрузить черновики", { description: String(error) }),
    );
  }, [loadDrafts]);
  useLiveData(["orders"], loadDrafts, { intervalMs: LIVE_FALLBACK_MS });

  const text = useDebouncedValue(query.trim());
  const purchases = usePurchases(filter, supplier, text);
  const summary = usePurchasesSummary().data;
  const refresh = useRefreshPurchases();
  const visible = useMemo(() => {
    const collected = drafts.filter(
      (draft) =>
        (filter === "all" || filter === "draft") &&
        matchesStoreOrderQuery(draft, text) &&
        (!supplier || draft.items.some((item) => itemSupplierId(draft, item) === supplier)),
    );
    return sortStoreOrderResults([...collected, ...purchases.orders], text);
  }, [drafts, purchases.orders, filter, text, supplier]);
  // Отправленный черновик закрывается, а заказ остаётся открытым, даже если стадия увела его с вкладки.
  const current = opened && visible.concat(drafts).find((order) => order.id === opened.id);
  const selected = opened?.status === "draft" ? (current ?? null) : (current ?? opened);
  const bulk = useStoreOrdersBulk(visible, (id) => setOpened((order) => (order?.id === id ? null : order)));

  const openOrder = (order: StoreOrder) => {
    if (order.status === "draft") selectDraft(order.id);
    setOpened(order);
  };

  const reset = () => {
    setFilter("all");
    setQuery("");
    setSupplier(null);
  };

  const updateStatus = (id: string, status: StoreOrderStatus) => {
    if (status === "draft") return;
    void movePurchase(id, status)
      .then(async (moved) => {
        setOpened((order) => (order?.id === id ? moved : order));
        await refresh();
        toast.success(`Заказ ${moved.number} — ${STORE_ORDER_STATUS_LABELS[status].toLocaleLowerCase()}`);
        if (status === "delivered") setOpened(null);
      })
      .catch((error: unknown) => toast.error("Не удалось изменить заказ", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6">
      <h1 className="sr-only">Закупки</h1>

      <OrdersStats summary={summary} drafts={drafts} />

      <div className="flex flex-col gap-3">
        <OrdersToolbar
          summary={summary}
          drafts={drafts.length}
          filter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          supplier={supplier}
          onSupplierChange={setSupplier}
          found={visible.length}
          more={purchases.hasNextPage}
        />

        {visible.length === 0 ? (
          <OrdersListEmpty query={purchases} onReset={reset} />
        ) : (
          <OrdersTable
            orders={visible}
            selected={bulk.selection.selectedKeys}
            onOpen={openOrder}
            onDelete={setDeleteTarget}
            onToggle={bulk.selection.toggle}
            onToggleAll={(checked) => bulk.selection.toggleAll(visible, checked)}
          />
        )}
        <OrdersListMore query={purchases} />
      </div>

      {bulk.selectedVisible.length > 0 ? (
        <StoreOrdersBulkBar
          count={bulk.selectedVisible.length}
          pending={bulk.pending}
          onStatus={() => bulk.setStatusOpen(true)}
          onDelete={() => bulk.setDeleteOpen(true)}
          onClear={bulk.selection.clear}
        />
      ) : null}

      <StoreOrdersBulkDialog
        key={bulk.statusOpen ? "open" : "closed"}
        open={bulk.statusOpen}
        onOpenChange={bulk.setStatusOpen}
        onApply={bulk.applyStatus}
      />
      <DeleteConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => (open ? undefined : setDeleteTarget(null))}
        title={deleteTarget?.status === "draft" ? "Удалить черновик?" : `Удалить заказ ${deleteTarget?.number ?? ""}?`}
        description={
          deleteTarget?.status === "draft"
            ? "Черновик исчезнет из вашего списка. Действие необратимо."
            : "Запись исчезнет только из вашего списка закупок. У поставщика она останется."
        }
        pending={bulk.pending}
        onConfirm={() => {
          if (!deleteTarget) return;
          bulk.removeOne(deleteTarget);
          setDeleteTarget(null);
        }}
      />
      <DeleteConfirmDialog
        open={bulk.deleteOpen}
        onOpenChange={bulk.setDeleteOpen}
        title="Удалить выбранные заказы?"
        description={`Будет удалено записей: ${bulk.selectedVisible.length}. Они исчезнут только из вашего списка.`}
        pending={bulk.pending}
        onConfirm={bulk.removeSelected}
      />
      <OrderDraftSheet
        key={selected?.id ?? "none"}
        order={selected?.status === "draft" ? selected : null}
        onOpenChange={(open) => (open ? undefined : setOpened(null))}
      />
      <OrderSheet
        order={selected && selected.status !== "draft" ? selected : null}
        onOpenChange={(open) => (open ? undefined : setOpened(null))}
        onStatusChange={updateStatus}
        onRemove={() => {
          if (selected) bulk.removeOne(selected);
        }}
        onMessage={(order: StoreOrder) => router.push(`/store/messages?chat=${order.supplierId}`)}
      />
    </div>
  );
}
