"use client";

import { useState } from "react";

import { toast } from "sonner";

import { productKey, type StoreProduct } from "../domain/product";
import { type BulkEditInput, bulkEditProducts, bulkRemoveProducts } from "./bulk-products";

/** Selection and the two bulk actions over the loaded products. */
export function useProductBulk({ items, refresh }: { items: StoreProduct[]; refresh: () => void }) {
  const [selected, setSelected] = useState<Map<string, StoreProduct>>(new Map());
  const [editing, setEditing] = useState(false);
  const [pending, setPending] = useState(false);
  const products = [...selected.values()];

  const toggle = (product: StoreProduct, checked: boolean) => {
    setSelected((current) => {
      const next = new Map(current);
      if (checked) next.set(productKey(product), product);
      else next.delete(productKey(product));
      return next;
    });
  };

  const toggleAll = (checked: boolean) => {
    setSelected(checked ? new Map(items.map((product) => [productKey(product), product])) : new Map());
  };

  const clear = () => setSelected(new Map());

  const apply = async (edit: BulkEditInput): Promise<boolean> => {
    if (products.length === 0) return false;
    setPending(true);
    try {
      const updated = await bulkEditProducts(products, edit);
      toast.success("Товары изменены", { description: `Обновлено: ${updated}` });
      clear();
      setEditing(false);
      refresh();
      return true;
    } catch (error) {
      toast.error("Не удалось изменить товары", { description: String(error) });
      return false;
    } finally {
      setPending(false);
    }
  };

  const remove = async (): Promise<boolean> => {
    if (products.length === 0) return false;
    setPending(true);
    try {
      const deleted = await bulkRemoveProducts(products);
      toast.success("Выбранные товары удалены", { description: `Удалено: ${deleted}` });
      clear();
      refresh();
      return true;
    } catch (error) {
      toast.error("Не удалось удалить товары", { description: String(error) });
      return false;
    } finally {
      setPending(false);
    }
  };

  return {
    selectedKeys: new Set(selected.keys()),
    count: selected.size,
    editing,
    setEditing,
    pending,
    toggle,
    toggleAll,
    clear,
    apply,
    remove,
  };
}
