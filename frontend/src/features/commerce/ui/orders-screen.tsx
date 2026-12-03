"use client";

import { useEffect, useMemo, useState } from "react";

import { PackageSearch } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useLiveRefresh } from "@/hooks/use-live-refresh";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";

import {
  ORDER_STATUS_LABELS,
  ordersOfSource,
  type Order,
  type OrderSource,
  type OrderStatus,
} from "../domain/orders";
import { matchesOrderFilter, matchesOrderQuery, type OrderFilter } from "../model/order-filters";
import { loadOrders, moveOrder } from "../model/orders";
import { OrderSheet } from "./order-sheet";
import { OrderSourceTabs } from "./order-source-tabs";
import { OrdersStats } from "./orders-stats";
import { OrdersTable } from "./orders-table";
import { OrdersToolbar } from "./orders-toolbar";

/** Orders from shops: a live queue with stages, filters and a detail panel. */
export function OrdersScreen() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [source, setSource] = useState<OrderSource>("cabinet");
  const [filter, setFilter] = useState<OrderFilter>("all");
  const [query, setQuery] = useState("");
  const [store, setStore] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    void loadOrders()
      .then(setOrders)
      .catch((error: unknown) => toast.error("Не удалось загрузить заказы", { description: String(error) }));
  }, []);
  const refresh = () =>
    loadOrders()
      .then(setOrders)
      .catch(() => undefined);
  useRefreshOnFocus(() => void refresh());
  useLiveRefresh(refresh);

  const scoped = useMemo(() => ordersOfSource(orders, source), [orders, source]);
  const visible = useMemo(
    () =>
      scoped
        .filter(
          (order) =>
            matchesOrderFilter(order, filter) &&
            matchesOrderQuery(order, query) &&
            (!store || order.storeName === store),
        )
        .sort((left, right) => right.createdAt - left.createdAt),
    [scoped, filter, query, store],
  );
  const stores = useMemo(
    () => [...new Set(scoped.map((order) => order.storeName))].sort((left, right) => left.localeCompare(right, "ru")),
    [scoped],
  );
  const selected = orders.find((order) => order.id === selectedId) ?? null;

  const reset = () => {
    setFilter("all");
    setQuery("");
    setStore(null);
  };

  const changeSource = (next: OrderSource) => {
    setSource(next);
    reset();
    setSelectedId(null);
  };

  const updateStatus = (id: string, status: OrderStatus) => {
    const order = orders.find((item) => item.id === id);
    void moveOrder(id, status)
      .then((mapped) => {
        setOrders((current) => current.map((item) => (item.id === id ? mapped : item)));
        toast.success(`Заказ ${order?.number ?? ""} — ${ORDER_STATUS_LABELS[status].toLocaleLowerCase()}`);
      })
      .catch((error: unknown) => toast.error("Не удалось изменить заказ", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Продажи</h1>

      <OrderSourceTabs orders={orders} value={source} onChange={changeSource} />

      <OrdersStats orders={scoped} />

      <div className="flex flex-col gap-3">
        <OrdersToolbar
          orders={scoped}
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
          <OrdersTable orders={visible} onOpen={(order) => setSelectedId(order.id)} />
        )}
      </div>

      <OrderSheet
        order={selected}
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
        onStatusChange={updateStatus}
      />
    </div>
  );
}
