"use client";

import { useState } from "react";

import { toast } from "sonner";

import { useRowSelection } from "@/hooks/use-row-selection";

import { SALE_STATUS_LABELS, type SaleStatus, type StoreSale } from "../domain/sale";
import { changeSalesStatus, removeSales } from "./sales";

/** Selection and bulk status/delete actions over the visible sales. */
export function useStoreSalesBulk(items: StoreSale[], refresh: () => void) {
  const selection = useRowSelection<StoreSale>((sale) => sale.id);
  const [statusOpen, setStatusOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const selectedVisible = items.filter((sale) => selection.selectedKeys.has(sale.id));

  const removeSelected = () => {
    if (selectedVisible.length === 0) return;
    setPending(true);
    void removeSales(selectedVisible.map((sale) => sale.id))
      .then((deleted) => {
        toast.success(`Удалено продаж: ${deleted}`);
        setDeleteOpen(false);
        selection.clear();
        refresh();
      })
      .catch((error: unknown) => toast.error("Не удалось удалить продажи", { description: String(error) }))
      .finally(() => setPending(false));
  };

  const applyStatus = (status: SaleStatus, reason: string): Promise<boolean> => {
    if (selectedVisible.length === 0) return Promise.resolve(false);
    setPending(true);
    return changeSalesStatus(
      selectedVisible.map((sale) => sale.id),
      status,
      reason,
    )
      .then((updated) => {
        toast.success(
          status === "refunded"
            ? "Возврат оформлен"
            : `Статус продаж — ${SALE_STATUS_LABELS[status].toLocaleLowerCase()}`,
          { description: `Обновлено продаж: ${updated}` },
        );
        selection.clear();
        refresh();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось изменить статус продаж", { description: String(error) });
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
    removeSelected,
    applyStatus,
  };
}
