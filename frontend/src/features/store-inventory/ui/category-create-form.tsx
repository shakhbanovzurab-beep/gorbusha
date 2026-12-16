"use client";

import { useState } from "react";

import { Plus } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { addCategory } from "../model/categories";

/** Создание категории верхнего уровня; подкатегории создаются из меню родителя или перетаскиванием. */
export function CategoryCreateForm({ onCreated }: { readonly onCreated: () => void }) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    setCreating(true);
    void addCategory(clean)
      .then(() => {
        toast.success("Категория создана");
        setName("");
        onCreated();
      })
      .catch((error: unknown) => toast.error("Не удалось создать категорию", { description: String(error) }))
      .finally(() => setCreating(false));
  };

  return (
    <form onSubmit={submit} className="flex items-center gap-2">
      <div className="min-w-0 flex-1">
        <Input
          aria-label="Название категории"
          value={name}
          maxLength={120}
          onChange={(event) => setName(event.target.value)}
          placeholder="Например, «Смартфоны»"
        />
      </div>
      <Button type="submit" disabled={creating || !name.trim()}>
        <Plus />
        Создать
      </Button>
    </form>
  );
}
