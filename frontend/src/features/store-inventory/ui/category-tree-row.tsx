"use client";

import { useDraggable, useDroppable } from "@dnd-kit/react";
import { cn } from "cn";
import { Folder, GripVertical } from "lucide-react";

import { Button } from "@/components/ui/button";
import { integer } from "@/features/store-portal/domain/format";

import { type CategoryTreeEntry, canNestCategory } from "../domain/category-tree";
import type { ProductCategory } from "../model/categories";
import { type CategoryAction, CategoryActionsButton, CategoryContextMenu } from "./category-menu";

function categoryIdOf(value: unknown): string | null {
  return typeof value === "object" && value !== null && "categoryId" in value && typeof value.categoryId === "string"
    ? value.categoryId
    : null;
}

/** Строка дерева категорий: ручка перетаскивания, вложенность отступом, товары и меню действий. */
export function CategoryTreeRow({
  entry,
  categories,
  onAction,
}: {
  entry: CategoryTreeEntry<ProductCategory>;
  categories: ProductCategory[];
  onAction: (action: CategoryAction, category: ProductCategory) => void;
}) {
  const { category, depth } = entry;
  const {
    ref: dragRef,
    handleRef,
    isDragging,
  } = useDraggable({
    id: `category:${category.id}`,
    type: "category",
    data: { categoryId: category.id },
  });
  const { ref: dropRef, isDropTarget } = useDroppable({
    id: `category-drop:${category.id}`,
    type: "category-drop",
    accept: (source) => {
      const dragged = categoryIdOf(source.data);
      return dragged !== null && canNestCategory(categories, dragged, category.id);
    },
    data: { categoryId: category.id },
  });

  return (
    <div
      ref={dropRef}
      style={{ paddingInlineStart: `${10 + depth * 20}px` }}
      className={cn(
        "border-b transition-colors last:border-b-0",
        isDropTarget && "bg-primary/5 ring-1 ring-primary ring-inset",
      )}
    >
      <CategoryContextMenu category={category} onAction={onAction}>
        <div
          ref={dragRef}
          inert={isDragging}
          className={cn("flex items-center justify-between gap-3 py-1.5 pe-2", isDragging && "opacity-40")}
        >
          <div className="flex min-w-0 items-center gap-1.5">
            <Button
              ref={handleRef}
              type="button"
              variant="ghost"
              size="icon-xs"
              aria-label={`Перетащить категорию ${category.name}`}
              className="cursor-grab text-muted-foreground active:cursor-grabbing"
            >
              <GripVertical />
            </Button>
            <Folder className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span className="truncate font-medium text-sm" dir="auto">
              {category.name}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <span
              title={
                category.totalProducts !== category.products
                  ? `Товаров с подкатегориями: ${integer(category.totalProducts)}`
                  : undefined
              }
              className="rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground text-xs tabular-nums"
            >
              {integer(category.totalProducts)}
            </span>
            <CategoryActionsButton category={category} onAction={onAction} />
          </div>
        </div>
      </CategoryContextMenu>
    </div>
  );
}
