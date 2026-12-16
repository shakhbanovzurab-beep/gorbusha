"use client";

import { useState } from "react";

import { Folder, Plus } from "lucide-react";
import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { integer } from "@/features/store-portal/domain/format";

import { addCategory, deleteCategory, type ProductCategory } from "../model/categories";
import { CategoryRenameDialog } from "./category-dialog";
import { type CategoryAction, CategoryActionsButton, CategoryContextMenu } from "./category-menu";
import { CategoryMoveDialog } from "./category-move-dialog";
import { CategoryValueDialog } from "./category-value-dialog";

interface Action {
  kind: CategoryAction;
  category: ProductCategory;
}

/** Settings › «Мои товары» › категории: создание, переименование, удаление и действия с товарами. */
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
  onDeleted: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [action, setAction] = useState<Action | null>(null);
  const [deleting, setDeleting] = useState(false);

  const create = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    setCreating(true);
    void addCategory(clean)
      .then(() => {
        toast.success("Категория создана");
        setName("");
        onChanged();
      })
      .catch((error: unknown) => toast.error("Не удалось создать категорию", { description: String(error) }))
      .finally(() => setCreating(false));
  };

  const confirmDelete = () => {
    if (action?.kind !== "delete") return;
    const { category } = action;
    setDeleting(true);
    void deleteCategory(category.name)
      .then(() => {
        toast.success(
          category.products > 0 ? "Категория удалена, товары перенесены в «Без категории»" : "Категория удалена",
        );
        onDeleted(category.name);
        onChanged();
        setAction(null);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить категорию", { description: String(error) }))
      .finally(() => setDeleting(false));
  };

  const deleteTarget = action?.kind === "delete" ? action.category : null;

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Категории товаров</DialogTitle>
            <DialogDescription>
              Создавайте категории, переименовывайте их и управляйте товарами в них.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={create} className="flex items-end gap-2">
            <div className="grid min-w-0 flex-1 gap-1.5">
              <Label htmlFor="new-category-name">Новая категория</Label>
              <Input
                id="new-category-name"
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

          {categories.length === 0 ? (
            <p className="rounded-lg border border-dashed px-4 py-6 text-center text-muted-foreground text-sm">
              Категорий пока нет. Создайте первую, чтобы разложить товары.
            </p>
          ) : (
            <div className="max-h-[min(24rem,50vh)] overflow-y-auto rounded-lg border bg-card">
              {categories.map((category) => (
                <CategoryContextMenu
                  key={category.name}
                  category={category}
                  onAction={(kind, item) => setAction({ kind, category: item })}
                >
                  <div className="flex items-center justify-between gap-3 border-b px-3 py-2 last:border-b-0">
                    <div className="flex min-w-0 items-center gap-2">
                      <Folder className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      <span className="truncate font-medium text-sm">{category.name}</span>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <span className="rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground text-xs tabular-nums">
                        {integer(category.products)}
                      </span>
                      <CategoryActionsButton
                        category={category}
                        onAction={(kind, item) => setAction({ kind, category: item })}
                      />
                    </div>
                  </div>
                </CategoryContextMenu>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>

      {action?.kind === "rename" ? (
        <CategoryRenameDialog
          key={action.category.name}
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
          key={action.category.name}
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
          key={`${action.kind}-${action.category.name}`}
          kind={action.kind}
          category={action.category}
          onClose={() => setAction(null)}
          onApplied={onChanged}
        />
      ) : null}
      <DeleteConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(next) => {
          if (!next && !deleting) setAction(null);
        }}
        title={`Удалить категорию «${deleteTarget?.name ?? ""}»?`}
        description={
          deleteTarget && deleteTarget.products > 0
            ? `Товары категории (${deleteTarget.products}) перейдут в «Без категории».`
            : "Пустая категория будет удалена."
        }
        pending={deleting}
        onConfirm={confirmDelete}
      />
    </>
  );
}
