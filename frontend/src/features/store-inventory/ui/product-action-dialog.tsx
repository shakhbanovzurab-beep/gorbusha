"use client";

import { useState } from "react";

import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { categoryOptions } from "../domain/category-tree";
import type { ProductRowAction, StoreProduct } from "../domain/product";
import { editProduct } from "../model/bulk-products";
import type { ProductCategory } from "../model/categories";

const UNCATEGORIZED = "__none__";

/** Move, markup or stock action for one product row, using the same bulk rules as the selection bar. */
export function ProductActionDialog({
  action,
  categories,
  onClose,
  onApplied,
}: {
  action: { kind: ProductRowAction; product: StoreProduct };
  categories: ProductCategory[];
  onClose: () => void;
  onApplied: () => void;
}) {
  const { kind, product } = action;
  const others = categoryOptions(categories).filter(
    (item) => item.name.toLocaleLowerCase() !== product.category.toLocaleLowerCase(),
  );
  const [destination, setDestination] = useState(() =>
    product.category === "" ? (others[0]?.name ?? UNCATEGORIZED) : UNCATEGORIZED,
  );
  const [value, setValue] = useState(kind === "stock" ? String(product.supply?.ownUnits ?? product.stock) : "");
  const [pending, setPending] = useState(false);
  const markup = kind === "markup";
  const stockHint = product.supply
    ? "Меняются только ваши единицы, остаток поставщика прибавляется к ним сам."
    : "Остаток товара станет указанным.";
  const move = kind === "move";

  const apply = () => {
    if (move) {
      const category = destination === UNCATEGORIZED ? "" : destination;
      setPending(true);
      void editProduct(product, { category })
        .then((updated) => {
          toast.success("Товар перемещён", { description: `Обновлено: ${updated}` });
          onApplied();
          onClose();
        })
        .catch((error: unknown) => toast.error("Не удалось переместить товар", { description: String(error) }))
        .finally(() => setPending(false));
      return;
    }
    const raw = value.trim();
    if (!raw) {
      toast.error(markup ? "Укажите наценку" : "Укажите остаток");
      return;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed < 0 || (markup && parsed > 10000)) {
      toast.error(markup ? "Наценка должна быть числом от 0 до 10000" : "Остаток должен быть неотрицательным числом");
      return;
    }
    const next = markup ? parsed : Math.trunc(parsed);
    setPending(true);
    void editProduct(product, markup ? { markupPercent: next } : { stock: next })
      .then((updated) => {
        toast.success(markup ? "Наценка установлена" : "Остаток изменён", {
          description: `Обновлено: ${updated}`,
        });
        onApplied();
        onClose();
      })
      .catch((error: unknown) =>
        toast.error(markup ? "Не удалось установить наценку" : "Не удалось изменить остаток", {
          description: String(error),
        }),
      )
      .finally(() => setPending(false));
  };

  let title = "Изменить остаток";
  if (move) title = "Переместить товар";
  else if (markup) title = "Установить наценку";
  let submitLabel = "Применить";
  if (move) submitLabel = pending ? "Перемещаем…" : "Переместить";
  else if (pending) submitLabel = "Применяем…";

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            {move ? `Выберите категорию для товара «${product.name}».` : `Товар «${product.name}».`}
          </DialogDescription>
        </DialogHeader>

        {move ? (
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
        ) : (
          <div className="grid gap-1.5">
            <Label htmlFor="product-action-value">{markup ? "Наценка от закупки, %" : "Новый остаток"}</Label>
            <Input
              id="product-action-value"
              type="number"
              min="0"
              step="1"
              value={value}
              onChange={(event) => setValue(event.target.value)}
              autoFocus
            />
            <p className="text-muted-foreground text-xs">
              {markup ? "Цена реализации = закупка + указанная наценка." : stockHint}
            </p>
          </div>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending || (!move && !value.trim())}>
            {submitLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
