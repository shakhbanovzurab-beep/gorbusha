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

import { addCategory, type ProductCategory } from "../model/categories";

/** Создание подкатегории внутри выбранной категории. */
export function CategorySubcategoryDialog({
  parent,
  onClose,
  onCreated,
}: {
  parent: ProductCategory;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    setPending(true);
    void addCategory(clean, parent.id)
      .then(() => {
        toast.success("Подкатегория создана");
        onCreated();
        onClose();
      })
      .catch((error: unknown) => toast.error("Не удалось создать подкатегорию", { description: String(error) }))
      .finally(() => setPending(false));
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-sm">
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Новая подкатегория</DialogTitle>
            <DialogDescription>
              Она появится внутри категории «{parent.name}» и станет её вложенной категорией.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-1.5">
            <Label htmlFor="subcategory-name">Название</Label>
            <Input
              id="subcategory-name"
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
              {pending ? "Создаём…" : "Создать"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
