"use client";

import { toast } from "sonner";

import type { StoreProduct } from "../domain/product";
import {
  addManualProduct,
  type ManualProductInput,
  type ProductEditInput,
  removeProduct,
  removeProductFromList,
  saveProduct,
} from "./products";

/** Create, edit and delete one product; the list refreshes after every success. */
export function useProductActions({ refresh, onDone }: { refresh: () => void; onDone: () => void }) {
  const create = (input: ManualProductInput): Promise<boolean> =>
    addManualProduct(input)
      .then(() => {
        toast.success("Товар добавлен");
        refresh();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось добавить товар", { description: String(error) });
        return false;
      });

  const save = (product: StoreProduct, input: ProductEditInput): Promise<boolean> =>
    saveProduct(product, input)
      .then(() => {
        toast.success("Товар сохранён");
        onDone();
        refresh();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось сохранить товар", { description: String(error) });
        return false;
      });

  const remove = (product: StoreProduct): Promise<boolean> =>
    removeProduct(product)
      .then(() => {
        toast.success(product.source === "manual" ? "Товар удалён" : "Настройки сброшены");
        onDone();
        refresh();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось удалить товар", { description: String(error) });
        return false;
      });

  const removeFromList = (product: StoreProduct): Promise<boolean> =>
    removeProductFromList(product)
      .then(() => {
        toast.success(product.source === "manual" ? "Товар удалён" : "Товар убран из «Моих товаров»");
        onDone();
        refresh();
        return true;
      })
      .catch((error: unknown) => {
        toast.error("Не удалось удалить товар", { description: String(error) });
        return false;
      });

  return { create, save, remove, removeFromList };
}
