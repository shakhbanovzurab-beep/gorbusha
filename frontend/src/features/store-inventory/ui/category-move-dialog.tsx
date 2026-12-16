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
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { editCategoryProducts, type ProductCategory } from "../model/categories";

const UNCATEGORIZED = "__none__";

/** Moves every product of a category to another category or to «Без категории». */
export function CategoryMoveDialog({
  category,
  categories,
  onClose,
  onMoved,
}: {
  category: ProductCategory;
  categories: ProductCategory[];
  onClose: () => void;
  onMoved: (destination: string) => void;
}) {
  const [destination, setDestination] = useState(UNCATEGORIZED);
  const [pending, setPending] = useState(false);
  const target = destination === UNCATEGORIZED ? "" : destination;
  const others = categories.filter((item) => item.name.toLocaleLowerCase() !== category.name.toLocaleLowerCase());

  const apply = () => {
    setPending(true);
    void editCategoryProducts(category.name, { category: target })
      .then((updated) => {
        toast.success("Товары перемещены", { description: `Обновлено: ${updated}` });
        onMoved(target);
        onClose();
      })
      .catch((error: unknown) => toast.error("Не удалось переместить товары", { description: String(error) }))
      .finally(() => setPending(false));
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Переместить товары</DialogTitle>
          <DialogDescription>
            Все товары категории «{category.name}» ({category.products}) перейдут в выбранную категорию.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-1.5">
          <Label htmlFor="category-move-destination">Куда переместить</Label>
          <Select value={destination} onValueChange={setDestination}>
            <SelectTrigger id="category-move-destination" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={UNCATEGORIZED}>Без категории</SelectItem>
              {others.map((item) => (
                <SelectItem key={item.name} value={item.name}>
                  {item.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending}>
            {pending ? "Перемещаем…" : "Переместить"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
