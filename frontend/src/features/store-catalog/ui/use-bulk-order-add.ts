"use client";

import { type Dispatch, type SetStateAction, useState } from "react";

import { toast } from "sonner";

import type { AddOrderItemInput } from "@/features/store-orders/model/store";

import { availableForOrder, type StoreProductRow } from "../model/products";
import { addRowsToOrder } from "./product-order";

/** Adds the selected market rows to the draft in backend-sized batches. */
export function useBulkOrderAdd({
  rows,
  selected,
  quantity,
  addItems,
  setSelected,
}: {
  rows: StoreProductRow[];
  selected: Set<string>;
  quantity: number;
  addItems: (items: AddOrderItemInput[]) => Promise<unknown>;
  setSelected: Dispatch<SetStateAction<Set<string>>>;
}) {
  const [pending, setPending] = useState(false);

  const addSelected = () => {
    const chosen = rows.filter((row) => selected.has(row.rowKey) && availableForOrder(row));
    if (chosen.length === 0) {
      toast.error("Выбранные товары закончились");
      return;
    }
    setPending(true);
    const addedKeys = new Set<string>();
    let added = 0;
    void addRowsToOrder(chosen, quantity, addItems, (progress) => {
      added = progress.added;
      for (const key of progress.rowKeys) addedKeys.add(key);
    })
      .then(() => {
        toast.success(`Добавлено позиций: ${chosen.length}`);
        setSelected(new Set());
      })
      .catch((error: unknown) => {
        if (added > 0) {
          setSelected((current) => {
            const next = new Set(current);
            for (const key of addedKeys) next.delete(key);
            return next;
          });
          toast.error("Не удалось добавить все товары", {
            description: `Добавлено позиций: ${added} из ${chosen.length}. ${String(error)}`,
          });
          return;
        }
        toast.error("Не удалось добавить в заказ", { description: String(error) });
      })
      .finally(() => setPending(false));
  };

  return { pending, addSelected };
}
