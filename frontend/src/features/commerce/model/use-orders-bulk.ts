"use client";

import { type Dispatch, type SetStateAction, useState } from "react";

import { toast } from "sonner";

import { useRowSelection } from "@/hooks/use-row-selection";

import type { Order, OrderStatus } from "../domain/orders";
import { moveOrders, removeOrder, removeOrders } from "./orders";

/** Selection, bulk status, bulk delete and single delete of the supplier's incoming orders. */
export function useCommerceOrdersBulk(
  visible: Order[],
  setOrders: Dispatch<SetStateAction<Order[]>>,
  refresh: () => Promise<void>,
) {
  const selection = useRowSelection<Order>((order) => order.id);
  const [statusOpen, setStatusOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const selectedVisible = visible.filter((order) => selection.selectedKeys.has(order.id));

  const removeOne = (order: Order) => {
    setPending(true);
    void removeOrder(order.id)
      .then(() => {
        selection.toggle(order, false);
        setOrders((current) => current.filter((item) => item.id !== order.id));
        toast.success(`Заказ ${order.number} удалён`);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить заказ", { description: String(error) }))
      .finally(() => setPending(false));
  };

  const removeSelected = () => {
    if (selectedVisible.length === 0) return;
    const ids = selectedVisible.map((order) => order.id);
    setPending(true);
    void removeOrders(ids)
      .then((deleted) => {
        const removed = new Set(ids);
        setOrders((current) => current.filter((item) => !removed.has(item.id)));
        selection.clear();
        setDeleteOpen(false);
        toast.success(`Удалено заказов: ${deleted}`);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить заказы", { description: String(error) }))
      .finally(() => setPending(false));
  };

  const applyStatus = (status: OrderStatus): Promise<boolean> => {
    if (selectedVisible.length === 0) return Promise.resolve(false);
    setPending(true);
    return moveOrders(
      selectedVisible.map((order) => order.id),
      status,
    )
      .then((result) =>
        refresh().then(() => {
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
        }),
      )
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
