"use client";

import { useMemo, useState } from "react";

import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { OrdersListEmpty, OrdersListMore } from "@/components/orders-list-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";

import { ORDER_STATUS_LABELS, type Order, type OrderStatus } from "../domain/orders";
import { type OrderFilter, sortOrderResults } from "../model/order-filters";
import { moveOrder, useIncomingOrders, useIncomingSummary, useRefreshIncoming } from "../model/orders";
import { useCommerceOrdersBulk } from "../model/use-orders-bulk";
import { OrderSheet } from "./order-sheet";
import { OrdersBulkBar } from "./orders-bulk-bar";
import { OrdersBulkDialog } from "./orders-bulk-dialog";
import { OrdersStats } from "./orders-stats";
import { OrdersTable } from "./orders-table";
import { OrdersToolbar } from "./orders-toolbar";

/** Orders from shops: a live queue with stages, filters and a detail panel. */
export function OrdersScreen() {
  const [filter, setFilter] = useState<OrderFilter>("all");
  const [query, setQuery] = useState("");
  const [store, setStore] = useState<string | null>(null);
  const [opened, setOpened] = useState<Order | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Order | null>(null);

  const text = useDebouncedValue(query.trim());
  const incoming = useIncomingOrders(filter, store, text);
  const summary = useIncomingSummary().data;
  const refresh = useRefreshIncoming();
  const visible = useMemo(() => sortOrderResults(incoming.orders, text), [incoming.orders, text]);
  // Открытый заказ остаётся открытым, даже если новая стадия увела его с этой вкладки.
  const selected = opened && (visible.find((order) => order.id === opened.id) ?? opened);
  const bulk = useCommerceOrdersBulk(visible, refresh);

  const reset = () => {
    setFilter("all");
    setQuery("");
    setStore(null);
  };

  const updateStatus = (id: string, status: OrderStatus) => {
    void moveOrder(id, status)
      .then(async (moved) => {
        setOpened((current) => (current?.id === id ? moved : current));
        await refresh();
        toast.success(`Заказ ${moved.number} — ${ORDER_STATUS_LABELS[status].toLocaleLowerCase()}`);
      })
      .catch((error: unknown) => toast.error("Не удалось изменить заказ", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6">
      <h1 className="sr-only">Продажи</h1>

      <OrdersStats summary={summary} />

      <div className="flex flex-col gap-3">
        <OrdersToolbar
          summary={summary}
          filter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          store={store}
          onStoreChange={setStore}
          found={visible.length}
          more={incoming.hasNextPage}
        />

        {visible.length === 0 ? (
          <OrdersListEmpty query={incoming} onReset={reset} />
        ) : (
          <OrdersTable
            orders={visible}
            selected={bulk.selection.selectedKeys}
            onOpen={setOpened}
            onDelete={setDeleteTarget}
            onToggle={bulk.selection.toggle}
            onToggleAll={(checked) => bulk.selection.toggleAll(visible, checked)}
          />
        )}
        <OrdersListMore query={incoming} />
      </div>

      {bulk.selectedVisible.length > 0 ? (
        <OrdersBulkBar
          count={bulk.selectedVisible.length}
          pending={bulk.pending}
          onStatus={() => bulk.setStatusOpen(true)}
          onDelete={() => bulk.setDeleteOpen(true)}
          onClear={bulk.selection.clear}
        />
      ) : null}

      <OrdersBulkDialog
        key={bulk.statusOpen ? "open" : "closed"}
        open={bulk.statusOpen}
        onOpenChange={bulk.setStatusOpen}
        onApply={bulk.applyStatus}
      />
      <DeleteConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => (open ? undefined : setDeleteTarget(null))}
        title={`Удалить заказ ${deleteTarget?.number ?? ""}?`}
        description="Запись исчезнет только из вашего списка заказов. У магазина она останется."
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
        description={`Будет удалено заказов: ${bulk.selectedVisible.length}. Они исчезнут только из вашего списка.`}
        pending={bulk.pending}
        onConfirm={bulk.removeSelected}
      />
      <OrderSheet
        order={selected}
        onOpenChange={(open) => (open ? undefined : setOpened(null))}
        onStatusChange={updateStatus}
      />
    </div>
  );
}
