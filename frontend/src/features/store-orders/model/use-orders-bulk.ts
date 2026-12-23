"use client";

import { useState } from "react";

import { toast } from "sonner";

import { useRowSelection } from "@/hooks/use-row-selection";

import type { StoreOrder } from "../domain/order";
import { movePurchases, removePurchases, type SentStatus, useRefreshPurchases } from "./orders";
import { useStoreDraftsStore } from "./store";

/** Selection, bulk status, bulk delete and single delete of the screen's purchase orders. */
export function useStoreOrdersBulk(visible: StoreOrder[], onRemoved: (id: string) => void) {
  const removeDrafts = useStoreDraftsStore((state) => state.removeDrafts);
  const refresh = useRefreshPurchases();
  const selection = useRowSelection<StoreOrder>((order) => order.id);
  const [statusOpen, setStatusOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const selectedVisible = visible.filter((order) => selection.selectedKeys.has(order.id));

  /** Черновики и отправленные заказы удаляются разными запросами; числа и список перечитываются один раз. */
  const remove = async (orders: StoreOrder[]): Promise<number> => {
    const ids = (draft: boolean) =>
      orders.filter((order) => (order.status === "draft") === draft).map((order) => order.id);
    const [drafts, sent] = await Promise.all([removeDrafts(ids(true)), removePurchases(ids(false))]);
    await refresh();
    return drafts + sent;
  };

  const removeOne = (order: StoreOrder) => {
    setPending(true);
    void remove([order])
      .then(() => {
        selection.toggle(order, false);
        onRemoved(order.id);
        toast.success(order.status === "draft" ? `Черновик ${order.number} удалён` : `Заказ ${order.number} удалён`);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить запись", { description: String(error) }))
      .finally(() => setPending(false));
  };

  const removeSelected = () => {
    if (selectedVisible.length === 0) return;
    setPending(true);
    void remove(selectedVisible)
      .then((count) => {
        toast.success(`Удалено записей: ${count}`);
        setDeleteOpen(false);
        const removed = new Set(selectedVisible.map((order) => order.id));
        for (const id of removed) onRemoved(id);
        selection.clear();
      })
      .catch((error: unknown) => toast.error("Не удалось удалить заказы", { description: String(error) }))
      .finally(() => setPending(false));
  };

  const applyStatus = (status: SentStatus): Promise<boolean> => {
    const targets = selectedVisible.filter((order) => order.status !== "draft");
    if (targets.length === 0) {
      toast.error("Среди выбранных только черновики");
      return Promise.resolve(false);
    }
    setPending(true);
    return movePurchases(
      targets.map((order) => order.id),
      status,
    )
      .then((result) => refresh().then(() => result))
      .then((result) => {
        if (result.updated > 0) {
          toast.success(`Статус обновлён: ${result.updated}`, {
            description: result.skipped > 0 ? `Пропущено заказов: ${result.skipped}` : undefined,
          });
          selection.clear();
          return true;
        }
        toast.error("Статус не изменён", {
          description:
            result.skipped > 0 ? `Ни один из ${result.skipped} заказов нельзя перевести в этот статус` : undefined,
        });
        return false;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось изменить статусы", { description: String(error) });
        return false;
      })
      .finally(() => setPending(false));
  };

  return {
    selection,
    selectedVisible,
    statusOpen,
    setStatusOpen,
    deleteOpen,
    setDeleteOpen,
    pending,
    removeOne,
    removeSelected,
    applyStatus,
  };
}
