"use client";

import { useState } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";

import type { ShelfLeftover } from "../domain/supply-shelf";
import type { ProductCategory } from "../model/categories";
import { refreshSupply } from "../model/use-supply";
import { CategoryDeleteDialog } from "./category-delete-dialog";

/** Категории, которые раньше могла создать трансляция: удаляет их только магазин и только с подтверждением. */
export function SupplyLeftovers({
  leftovers,
  categories,
}: {
  leftovers: ShelfLeftover[];
  categories: ProductCategory[];
}) {
  const client = useQueryClient();
  const [removing, setRemoving] = useState<string | null>(null);
  const category = categories.find((item) => item.id === removing);
  if (leftovers.length === 0) return null;

  return (
    <section aria-labelledby="supply-leftovers" className="mb-3 flex flex-col gap-2 rounded-lg border p-3">
      <h3 id="supply-leftovers" className="font-medium text-sm">
        Возможно, лишние категории
      </h3>
      <p className="text-muted-foreground text-xs">
        Раньше трансляция сама создавала категории. В этих нет ваших собственных товаров. Если они не нужны, удалите их:
        товары поставщиков встанут в остальные ваши категории.
      </p>
      <ul className="flex flex-wrap gap-2">
        {leftovers.map((item) => (
          <li key={item.id}>
            <Button type="button" size="sm" variant="outline" onClick={() => setRemoving(item.id)}>
              Удалить «{item.name}»
            </Button>
          </li>
        ))}
      </ul>
      {category ? (
        <CategoryDeleteDialog
          category={category}
          categories={categories}
          goodsNote="Товары поставщиков из неё встанут в остальные ваши категории, а без подходящей останутся без категории."
          onClose={() => setRemoving(null)}
          onDeleted={() => void refreshSupply(client)}
        />
      ) : null}
    </section>
  );
}
