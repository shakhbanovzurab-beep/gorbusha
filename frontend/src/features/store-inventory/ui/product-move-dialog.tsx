"use client";

import { useState } from "react";

import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { categoryOptions } from "../domain/category-tree";
import type { StoreProduct } from "../domain/product";
import type { ProductCategory } from "../model/categories";
import { useProductEdit } from "../model/use-product-edit";
import { ProductActionFrame } from "./product-action-frame";

const UNCATEGORIZED = "__none__";

/** Перемещение одного товара в другую категорию. */
export function ProductMoveDialog({
  product,
  categories,
  onClose,
  onApplied,
}: {
  product: StoreProduct;
  categories: ProductCategory[];
  onClose: () => void;
  onApplied: () => void;
}) {
  const others = categoryOptions(categories).filter(
    (item) => item.name.toLocaleLowerCase() !== product.category.toLocaleLowerCase(),
  );
  const [destination, setDestination] = useState(() =>
    product.category === "" ? (others[0]?.name ?? UNCATEGORIZED) : UNCATEGORIZED,
  );
  const { pending, save } = useProductEdit(product, onApplied, onClose);

  return (
    <ProductActionFrame
      title="Переместить товар"
      description={`Выберите категорию для товара «${product.name}».`}
      submitLabel={pending ? "Перемещаем…" : "Переместить"}
      submitDisabled={pending}
      pending={pending}
      onSubmit={() =>
        save(
          { category: destination === UNCATEGORIZED ? "" : destination },
          { done: "Товар перемещён", failed: "Не удалось переместить товар" },
        )
      }
      onClose={onClose}
    >
      <div className="grid gap-1.5">
        <Label htmlFor="product-action-category">Куда переместить</Label>
        <Select value={destination} onValueChange={setDestination}>
          <SelectTrigger id="product-action-category" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={UNCATEGORIZED}>Без категории</SelectItem>
            {others.map((item) => (
              <SelectItem key={item.name} value={item.name}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </ProductActionFrame>
  );
}
