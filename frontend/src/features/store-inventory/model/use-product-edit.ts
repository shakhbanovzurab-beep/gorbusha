import { useState } from "react";

import { toast } from "sonner";

import type { StoreProduct } from "../domain/product";
import { editProduct } from "./bulk-products";

type ProductEdit = Parameters<typeof editProduct>[1];

/** Одно изменение товара из диалога: ожидание, сообщение об итоге и закрытие после успеха. */
export function useProductEdit(product: StoreProduct, onApplied: () => void, onClose: () => void) {
  const [pending, setPending] = useState(false);

  const save = (edit: ProductEdit, messages: { done: string; failed: string }) => {
    setPending(true);
    void editProduct(product, edit)
      .then((updated) => {
        toast.success(messages.done, { description: `Обновлено: ${updated}` });
        onApplied();
        onClose();
      })
      .catch((error: unknown) => toast.error(messages.failed, { description: String(error) }))
      .finally(() => setPending(false));
  };

  return { pending, save };
}
