"use client";

import { useState } from "react";

import { DragDropProvider, type DragEndEvent, DragOverlay, type DragStartEvent, useDroppable } from "@dnd-kit/react";
import { cn } from "cn";
import { FolderInput } from "lucide-react";
import { toast } from "sonner";

import { canNestCategory, categoryTree } from "../domain/category-tree";
import { moveCategory, type ProductCategory } from "../model/categories";
import type { CategoryAction } from "./category-menu";
import { CategoryTreeRow } from "./category-tree-row";

function categoryIdOf(value: unknown): string | null {
  return typeof value === "object" && value !== null && "categoryId" in value && typeof value.categoryId === "string"
    ? value.categoryId
    : null;
}

function isRootTarget(value: unknown): boolean {
  return typeof value === "object" && value !== null && "root" in value && value.root === true;
}

/** Зона «на верхний уровень»: перетаскивание сюда вынимает категорию из родителя. */
function RootDropZone() {
  const { ref, isDropTarget } = useDroppable({
    id: "category-root-drop",
    type: "category-root",
    accept: "category",
    data: { root: true },
  });
  return (
    <div
      ref={ref}
      className={cn(
        "mt-2 flex items-center justify-center gap-2 rounded-lg border border-dashed px-3 py-2 text-muted-foreground text-xs transition-colors",
        isDropTarget && "border-primary bg-primary/5 text-primary",
      )}
    >
      <FolderInput className="size-3.5 shrink-0" aria-hidden="true" />
      Перетащите сюда, чтобы выйти на верхний уровень
    </div>
  );
}

/** Дерево категорий с перетаскиванием: на строку — вложить, в зону ниже — поднять на верхний уровень. */
export function CategoryTreeEditor({
  categories,
  onAction,
  onChanged,
}: {
  categories: ProductCategory[];
  onAction: (action: CategoryAction, category: ProductCategory) => void;
  onChanged: () => void;
}) {
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const rows = categoryTree(categories);
  const dragged = draggingId === null ? null : categories.find((item) => item.id === draggingId);

  const start = (event: DragStartEvent) => {
    setDraggingId(categoryIdOf(event.operation.source?.data));
  };

  const finish = (event: DragEndEvent) => {
    setDraggingId(null);
    const { source, target } = event.operation;
    if (event.canceled || !source || !target) return;
    const sourceId = categoryIdOf(source.data);
    if (sourceId === null) return;
    let parentId: string | null;
    if (isRootTarget(target.data)) {
      parentId = null;
    } else {
      const targetId = categoryIdOf(target.data);
      if (targetId === null || !canNestCategory(categories, sourceId, targetId)) return;
      parentId = targetId;
    }
    const category = categories.find((item) => item.id === sourceId);
    if (!category || category.parentId === parentId) return;
    void moveCategory(category.name, parentId)
      .then(() => {
        toast.success(parentId === null ? "Категория на верхнем уровне" : "Категория вложена");
        onChanged();
      })
      .catch((error: unknown) => toast.error("Не удалось переместить категорию", { description: String(error) }));
  };

  return (
    <DragDropProvider onDragStart={start} onDragEnd={finish}>
      <p className="text-muted-foreground text-xs">
        Перетащите категорию на другую, чтобы вложить её. Порядок внутри уровня — по названию.
      </p>
      <div className="mt-2 max-h-[min(24rem,50vh)] overflow-y-auto rounded-lg border bg-card">
        {rows.map((entry) => (
          <CategoryTreeRow key={entry.category.id} entry={entry} categories={categories} onAction={onAction} />
        ))}
      </div>
      <RootDropZone />
      <DragOverlay dropAnimation={null}>
        {dragged ? (
          <div className="flex max-w-64 items-center gap-2 rounded-lg border bg-popover px-3 py-1.5 text-popover-foreground text-sm shadow-lg">
            <span className="truncate" dir="auto">
              {dragged.name}
            </span>
          </div>
        ) : null}
      </DragOverlay>
    </DragDropProvider>
  );
}
