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

import { type ProductCategory, renameCategory } from "../model/categories";

/** Renames one category together with every product filed under it. */
export function CategoryRenameDialog({
  category,
  onClose,
  onRenamed,
}: {
  category: ProductCategory;
  onClose: () => void;
  onRenamed: (oldName: string, category: ProductCategory) => void;
}) {
  const [name, setName] = useState(category.name);
  const [pending, setPending] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    if (clean === category.name) {
      onClose();
      return;
    }
    setPending(true);
    void renameCategory(category.name, clean)
      .then((updated) => {
        toast.success("Категория переименована");
        onRenamed(category.name, updated);
        onClose();
      })
      .catch((error: unknown) => toast.error("Не удалось переименовать категорию", { description: String(error) }))
      .finally(() => setPending(false));
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-sm">
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Переименовать категорию</DialogTitle>
            <DialogDescription>
              Новое название получат категория «{category.name}» и товары, назначенные ей напрямую.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-1.5">
            <Label htmlFor="category-rename-name">Название</Label>
            <Input
              id="category-rename-name"
              value={name}
              maxLength={120}
              onChange={(event) => setName(event.target.value)}
              autoFocus
              required
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
              Отмена
            </Button>
            <Button type="submit" disabled={pending || !name.trim()}>
              {pending ? "Сохраняем…" : "Сохранить"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
