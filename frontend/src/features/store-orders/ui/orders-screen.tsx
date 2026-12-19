"use client";

import { useEffect, useMemo, useState } from "react";

import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { useLiveRefresh } from "@/hooks/use-live-refresh";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useRouter } from "@/lib/navigation";

import {
  matchesStoreOrderFilter,
  matchesStoreOrderQuery,
  STORE_ORDER_STATUS_LABELS,
  type StoreOrder,
  type StoreOrderFilter,
  type StoreOrderStatus,
  sortStoreOrderResults,
} from "../domain/order";
import { useStoreOrdersStore } from "../model/store";
import { useStoreOrdersBulk } from "../model/use-orders-bulk";
import { useStoreOrdersLive } from "../model/use-orders-live";
import { OrderDraftSheet } from "./order-draft-sheet";
import { OrderSheet } from "./order-sheet";
import { StoreOrdersBulkBar } from "./orders-bulk-bar";
import { StoreOrdersBulkDialog } from "./orders-bulk-dialog";
import { StoreOrdersResults } from "./orders-results";
import { OrdersStats } from "./orders-stats";
import { OrdersToolbar } from "./orders-toolbar";

/** The shop's purchase orders: supplier orders, drafts collected from the market, and their route to receipt. */
export function OrdersScreen() {
  const orders = useStoreOrdersStore((state) => state.orders);
  const setStatus = useStoreOrdersStore((state) => state.setStatus);
  const selectDraft = useStoreOrdersStore((state) => state.selectDraft);
  const load = useStoreOrdersStore((state) => state.load);
  const router = useRouter();

  const [filter, setFilter] = useState<StoreOrderFilter>("all");
  const [query, setQuery] = useState("");
  const [supplier, setSupplier] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<StoreOrder | null>(null);

  useEffect(() => {
    void load().catch((error: unknown) => toast.error("Не удалось загрузить заказы", { description: String(error) }));
  }, [load]);
  useRefreshOnFocus(() => void load().catch(() => undefined));
  useLiveRefresh(() => load().catch(() => undefined));
  useStoreOrdersLive();

  const visible = useMemo(
    () =>
      sortStoreOrderResults(
        orders.filter(
          (order) =>
            matchesStoreOrderFilter(order, filter) &&
            matchesStoreOrderQuery(order, query) &&
            (!supplier || order.supplierName === supplier),
        ),
        query,
      ),
    [orders, filter, query, supplier],
  );
  const suppliers = useMemo(
    () =>
      [...new Set(orders.map((order) => order.supplierName))].sort((left, right) => left.localeCompare(right, "ru")),
    [orders],
  );
  const selected = orders.find((order) => order.id === selectedId) ?? null;
  const bulk = useStoreOrdersBulk(visible, (id) => {
    if (selectedId === id) setSelectedId(null);
  });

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

        <StoreOrdersResults
          orders={visible}
          selected={bulk.selection.selectedKeys}
          onOpen={openOrder}
          onDelete={setDeleteTarget}
          onToggle={bulk.selection.toggle}
          onToggleAll={(checked) => bulk.selection.toggleAll(visible, checked)}
          onReset={reset}
        />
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
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
      />
      <OrderSheet
        order={selected && selected.status !== "draft" ? selected : null}
        onOpenChange={(open) => (open ? undefined : setSelectedId(null))}
        onStatusChange={updateStatus}
        onRemove={(id) => {
          const order = orders.find((item) => item.id === id);
          if (order) bulk.removeOne(order);
        }}
        onMessage={(order: StoreOrder) => router.push(`/store/messages?chat=${order.supplierId}`)}
      />
    </div>
  );
}
