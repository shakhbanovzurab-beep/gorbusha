"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { PackageSearch } from "lucide-react";
import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { Button } from "@/components/ui/button";
import { useLiveRefresh } from "@/hooks/use-live-refresh";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";

import { ORDER_STATUS_LABELS, type Order, type OrderStatus, type PaymentStatus } from "../domain/orders";
import { matchesOrderFilter, matchesOrderQuery, type OrderFilter } from "../model/order-filters";
import { loadOrders, moveOrder } from "../model/orders";
import { useCommerceOrdersBulk } from "../model/use-orders-bulk";
import { useOrdersLive } from "../model/use-orders-live";
import { OrderSheet } from "./order-sheet";
import { OrdersBulkBar } from "./orders-bulk-bar";
import { OrdersBulkDialog } from "./orders-bulk-dialog";
import { OrdersStats } from "./orders-stats";
import { OrdersTable } from "./orders-table";
import { OrdersToolbar } from "./orders-toolbar";

/** Orders from shops: a live queue with stages, filters and a detail panel. */
export function OrdersScreen() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [filter, setFilter] = useState<OrderFilter>("all");
  const [query, setQuery] = useState("");
  const [store, setStore] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Order | null>(null);
  const latestRequest = useRef(0);

  const refresh = (announce = false) => {
    const request = ++latestRequest.current;
    return loadOrders()
      .then((rows) => {
        if (request === latestRequest.current) setOrders(rows);
      })
      .catch((error: unknown) => {
        if (announce && request === latestRequest.current)
          toast.error("Не удалось загрузить заказы", { description: String(error) });
      });
  };

  useEffect(() => {
    let active = true;
    const request = ++latestRequest.current;
    void loadOrders()
      .then((rows) => {
        if (active && request === latestRequest.current) setOrders(rows);
      })
      .catch((error: unknown) => {
        if (active && request === latestRequest.current)
          toast.error("Не удалось загрузить заказы", { description: String(error) });
      });
    return () => {
      active = false;
    };
  }, []);
  useRefreshOnFocus(() => void refresh());
  useLiveRefresh(refresh);
  useOrdersLive(
    (id: string, status: OrderStatus, payment?: PaymentStatus) => {
      latestRequest.current += 1;
      setOrders((current) =>
        current.map((order) => (order.id === id ? { ...order, status, payment: payment ?? order.payment } : order)),
      );
    },
    () => void refresh(),
  );

  const visible = useMemo(
    () =>
      orders
        .filter(
          (order) =>
            matchesOrderFilter(order, filter) &&
            matchesOrderQuery(order, query) &&
            (!store || order.storeName === store),
        )
        .sort((left, right) => right.createdAt - left.createdAt),
    [orders, filter, query, store],
  );
  const stores = useMemo(
    () => [...new Set(orders.map((order) => order.storeName))].sort((left, right) => left.localeCompare(right, "ru")),
    [orders],
  );
  const selected = orders.find((order) => order.id === selectedId) ?? null;
  const bulk = useCommerceOrdersBulk(visible, setOrders, refresh);

  const reset = () => {
    setFilter("all");
    setQuery("");
    setStore(null);
  };

  const updateStatus = (id: string, status: OrderStatus) => {
    const order = orders.find((item) => item.id === id);
    void moveOrder(id, status)
      .then((mapped) => {
        latestRequest.current += 1;
        setOrders((current) => current.map((item) => (item.id === id ? mapped : item)));
        toast.success(`Заказ ${order?.number ?? ""} — ${ORDER_STATUS_LABELS[status].toLocaleLowerCase()}`);
      })
      .catch((error: unknown) => toast.error("Не удалось изменить заказ", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Продажи</h1>

      <OrdersStats orders={orders} />

      <div className="flex flex-col gap-3">
        <OrdersToolbar
          orders={orders}
          filter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          store={store}
          onStoreChange={setStore}
          stores={stores}
          found={visible.length}
        />

        {visible.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <PackageSearch className="size-8 text-muted-foreground" aria-hidden="true" />
            <div>
              <p className="font-medium">Заказов не найдено</p>
              <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
            </div>
            <Button type="button" variant="outline" onClick={reset}>
              Сбросить фильтры
            </Button>
          </div>
        ) : (
          <OrdersTable
            orders={visible}
            selected={bulk.selection.selectedKeys}
            onOpen={(order) => setSelectedId(order.id)}
            onDelete={setDeleteTarget}
            onToggle={bulk.selection.toggle}
            onToggleAll={(checked) => bulk.selection.toggleAll(visible, checked)}
          />
        )}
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
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
        onStatusChange={updateStatus}
      />
    </div>
  );
}
