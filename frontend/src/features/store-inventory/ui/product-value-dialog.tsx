"use client";

import { useState } from "react";

import { toast } from "sonner";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import type { StoreProduct } from "../domain/product";
import type { ValueAction } from "../domain/value-action";
import { useProductEdit } from "../model/use-product-edit";
import { ProductActionFrame } from "./product-action-frame";

/** Одно число для одного товара: наценка или остаток. */
export function ProductValueDialog({
  action,
  product,
  onClose,
  onApplied,
}: {
  action: ValueAction;
  product: StoreProduct;
  onClose: () => void;
  onApplied: () => void;
}) {
  const [value, setValue] = useState(() => action.initial(product));
  const { pending, save } = useProductEdit(product, onApplied, onClose);

  const apply = () => {
    const raw = value.trim();
    if (!raw) {
      toast.error(action.empty);
      return;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > action.max) {
      toast.error(action.invalid);
      return;
    }
    save(action.edit(parsed), action);
  };

  return (
    <ProductActionFrame
      title={action.title}
      description={`Товар «${product.name}».`}
      submitLabel={pending ? "Применяем…" : "Применить"}
      submitDisabled={pending || !value.trim()}
      pending={pending}
      onSubmit={apply}
      onClose={onClose}
    >
      <div className="grid gap-1.5">
        <Label htmlFor="product-action-value">{action.label}</Label>
        <Input
          id="product-action-value"
          type="number"
          min="0"
          step="1"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          autoFocus
        />
        <p className="text-muted-foreground text-xs">{action.hint(product)}</p>
      </div>
    </ProductActionFrame>
  );
}
