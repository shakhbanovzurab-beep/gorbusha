"use client";

import { useState } from "react";

import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import type { ProductCategory } from "../model/categories";
import { CategoryCreateForm } from "./category-create-form";
import { CategoryDeleteDialog } from "./category-delete-dialog";
import { CategoryRenameDialog } from "./category-dialog";
import type { CategoryAction } from "./category-menu";
import { CategoryMoveDialog } from "./category-move-dialog";
import { CategorySubcategoryDialog } from "./category-subcategory-dialog";
import { CategoryTreeEditor } from "./category-tree";
import { CategoryValueDialog } from "./category-value-dialog";

interface Action {
  kind: CategoryAction;
  category: ProductCategory;
}

/** «Мои товары» › категории: дерево, создание подкатегорий, перетаскивание и действия с товарами. */
export function CategoryManagerDialog({
  open,
  onOpenChange,
  categories,
  onChanged,
  onRenamed,
  onMoved,
  onDeleted,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  categories: ProductCategory[];
  onChanged: () => void;
  onRenamed: (oldName: string, newName: string) => void;
  onMoved: (name: string, destination: string) => void;
  onDeleted: (names: readonly string[]) => void;
}) {
  const [action, setAction] = useState<Action | null>(null);

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-xl" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>Категории товаров</DialogTitle>
          </DialogHeader>

          <CategoryCreateForm onCreated={onChanged} />

          {categories.length === 0 ? (
            <p className="rounded-lg border border-dashed px-4 py-6 text-center text-muted-foreground text-sm">
              Категорий пока нет. Создайте первую, чтобы разложить товары.
            </p>
          ) : (
            <CategoryTreeEditor
              categories={categories}
              onAction={(kind, category) => setAction({ kind, category })}
              onChanged={onChanged}
            />
          )}
        </DialogContent>
      </Dialog>

      {action?.kind === "subcategory" ? (
        <CategorySubcategoryDialog
          key={`sub-${action.category.id}`}
          parent={action.category}
          onClose={() => setAction(null)}
          onCreated={onChanged}
        />
      ) : null}
      {action?.kind === "rename" ? (
        <CategoryRenameDialog
          key={`rename-${action.category.id}`}
          category={action.category}
          onClose={() => setAction(null)}
          onRenamed={(oldName, updated) => {
            onRenamed(oldName, updated.name);
            onChanged();
            setAction(null);
          }}
        />
      ) : null}
      {action?.kind === "move" ? (
        <CategoryMoveDialog
          key={`move-${action.category.id}`}
          category={action.category}
          categories={categories}
          onClose={() => setAction(null)}
          onMoved={(destination) => {
            onMoved(action.category.name, destination);
            onChanged();
          }}
        />
      ) : null}
      {action?.kind === "markup" || action?.kind === "stock" ? (
        <CategoryValueDialog
          key={`${action.kind}-${action.category.id}`}
          kind={action.kind}
          category={action.category}
          onClose={() => setAction(null)}
          onApplied={onChanged}
        />
      ) : null}
      {action?.kind === "delete" ? (
        <CategoryDeleteDialog
          key={`delete-${action.category.id}`}
          category={action.category}
          categories={categories}
          onClose={() => setAction(null)}
          onDeleted={(names) => {
            onDeleted(names);
            onChanged();
          }}
        />
      ) : null}
    </>
  );
}
