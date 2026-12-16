"use client";

import { useState } from "react";

import { toast } from "sonner";

import { useRowSelection } from "@/hooks/use-row-selection";

import type { StoreOrder, StoreOrderStatus } from "../domain/order";
import { useStoreOrdersStore } from "./store";

/** Selection, bulk status, bulk delete and single delete of the screen's purchase orders. */
export function useStoreOrdersBulk(visible: StoreOrder[], onRemoved: (id: string) => void) {
  const remove = useStoreOrdersStore((state) => state.remove);
  const removeMany = useStoreOrdersStore((state) => state.removeMany);
  const bulkTransition = useStoreOrdersStore((state) => state.bulkTransition);
  const selection = useRowSelection<StoreOrder>((order) => order.id);
  const [statusOpen, setStatusOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const selectedVisible = visible.filter((order) => selection.selectedKeys.has(order.id));

  const removeOne = (order: StoreOrder) => {
    setPending(true);
    void remove(order.id)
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
    void removeMany(selectedVisible.map((order) => order.id))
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

  const applyStatus = (status: Exclude<StoreOrderStatus, "draft">): Promise<boolean> => {
    const targets = selectedVisible.filter((order) => order.status !== "draft");
    if (targets.length === 0) {
      toast.error("Среди выбранных только черновики");
      return Promise.resolve(false);
    }
    setPending(true);
    return bulkTransition(
      targets.map((order) => order.id),
      status,
    )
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
