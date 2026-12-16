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

import { editCategoryProducts, type ProductCategory } from "../model/categories";

type Kind = "markup" | "stock";

/** Applies one markup percentage or one stock value to every product of a category. */
export function CategoryValueDialog({
  kind,
  category,
  onClose,
  onApplied,
}: {
  kind: Kind;
  category: ProductCategory;
  onClose: () => void;
  onApplied: () => void;
}) {
  const [value, setValue] = useState("");
  const [pending, setPending] = useState(false);
  const markup = kind === "markup";

  const apply = () => {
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
    void editCategoryProducts(category.name, markup ? { markupPercent: next } : { stock: next })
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

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{markup ? "Установить наценку" : "Изменить остаток"}</DialogTitle>
          <DialogDescription>
            Для всех товаров категории «{category.name}» и её подкатегорий ({category.totalProducts}).
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-1.5">
          <Label htmlFor="category-value">{markup ? "Наценка от закупки, %" : "Новый остаток"}</Label>
          <Input
            id="category-value"
            type="number"
            min="0"
            step="1"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            autoFocus
          />
          <p className="text-muted-foreground text-xs">
            {markup
              ? "Цена каждого товара = закупка + указанная наценка."
              : "Остаток каждого товара категории станет указанным."}
          </p>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending || !value.trim()}>
            {pending ? "Применяем…" : "Применить"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
