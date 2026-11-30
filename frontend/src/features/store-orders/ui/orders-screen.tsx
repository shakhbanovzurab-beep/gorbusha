"use client";

import { useEffect, useMemo, useState } from "react";

import { ShoppingCart } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useRouter } from "@/lib/navigation";

import {
  matchesStoreOrderFilter,
  matchesStoreOrderQuery,
  STORE_ORDER_STATUS_LABELS,
  type StoreOrder,
  type StoreOrderFilter,
  type StoreOrderStatus,
} from "../domain/order";
import { useStoreOrdersStore } from "../model/store";
import { OrderDraftSheet } from "./order-draft-sheet";
import { OrderSheet } from "./order-sheet";
import { OrdersStats } from "./orders-stats";
import { OrdersTable } from "./orders-table";
import { OrdersToolbar } from "./orders-toolbar";

/** The shop's purchase orders: supplier orders, drafts collected from the market, and their route to receipt. */
export function OrdersScreen() {
  const orders = useStoreOrdersStore((state) => state.orders);
  const setStatus = useStoreOrdersStore((state) => state.setStatus);
  const remove = useStoreOrdersStore((state) => state.remove);
  const selectDraft = useStoreOrdersStore((state) => state.selectDraft);
  const load = useStoreOrdersStore((state) => state.load);
  const router = useRouter();

  const [filter, setFilter] = useState<StoreOrderFilter>("all");
  const [query, setQuery] = useState("");
  const [supplier, setSupplier] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    void load().catch((error: unknown) => toast.error("Не удалось загрузить заказы", { description: String(error) }));
  }, [load]);
  useRefreshOnFocus(() => void load().catch(() => undefined));

  const visible = useMemo(
    () =>
      orders
        .filter(
          (order) =>
            matchesStoreOrderFilter(order, filter) &&
            matchesStoreOrderQuery(order, query) &&
            (!supplier || order.supplierName === supplier),
        )
        .toSorted((left, right) => right.createdAt - left.createdAt),
    [orders, filter, query, supplier],
  );
  const suppliers = useMemo(
    () =>
      [...new Set(orders.map((order) => order.supplierName))].sort((left, right) => left.localeCompare(right, "ru")),
    [orders],
  );
  const selected = orders.find((order) => order.id === selectedId) ?? null;

  const openOrder = (order: StoreOrder) => {
    if (order.status === "draft") selectDraft(order.id);
    setSelectedId(order.id);
  };

  const reset = () => {
    setFilter("all");
    setQuery("");
    setSupplier(null);
  };

  const updateStatus = (id: string, status: StoreOrderStatus) => {
    const order = orders.find((item) => item.id === id);
    void setStatus(id, status)
      .then(() => {
        toast.success(`Заказ ${order?.number ?? ""} — ${STORE_ORDER_STATUS_LABELS[status].toLocaleLowerCase()}`);
        if (status === "delivered") setSelectedId(null);
      })
      .catch((error: unknown) => toast.error("Не удалось изменить заказ", { description: String(error) }));
  };

  const removeOrder = (id: string) => {
    const order = orders.find((item) => item.id === id);
    void remove(id)
      .then(() => {
        setSelectedId(null);
        toast.success(`Черновик ${order?.number ?? ""} удалён`);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить черновик", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Закупки</h1>

      <OrdersStats orders={orders} />

      <div className="flex flex-col gap-3">
        <OrdersToolbar
          orders={orders}
          filter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          supplier={supplier}
          onSupplierChange={setSupplier}
          suppliers={suppliers}
          found={visible.length}
        />

        {visible.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <ShoppingCart className="size-8 text-muted-foreground" aria-hidden="true" />
            <div>
              <p className="font-medium">Заказы не найдены</p>
              <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
            </div>
            <Button type="button" variant="outline" onClick={reset}>
              Сбросить фильтры
            </Button>
          </div>
        ) : (
          <OrdersTable orders={visible} onOpen={openOrder} />
        )}
      </div>

      <OrderDraftSheet
        key={selected?.id ?? "none"}
        order={selected?.status === "draft" ? selected : null}
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
      />
      <OrderSheet
        order={selected && selected.status !== "draft" ? selected : null}
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
        onStatusChange={updateStatus}
        onRemove={removeOrder}
        onMessage={(order: StoreOrder) => router.push(`/store/messages?chat=${order.supplierId}`)}
      />
    </div>
  );
}
