"use client";

import { useState } from "react";

import { toast } from "sonner";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";

import { subtreeIds } from "../domain/category-tree";
import { deleteCategory, type ProductCategory } from "../model/categories";

/** Подтверждение удаления категории вместе с её подкатегориями. */
export function CategoryDeleteDialog({
  category,
  categories,
  goodsNote,
  onClose,
  onDeleted,
}: {
  category: ProductCategory;
  categories: ProductCategory[];
  /** Куда денутся товары, если не в «Без категории». */
  goodsNote?: string;
  onClose: () => void;
  onDeleted: (names: readonly string[]) => void;
}) {
  const [deleting, setDeleting] = useState(false);
  const removed = subtreeIds(categories, category.id);
  const names = categories.filter((item) => removed.has(item.id)).map((item) => item.name);
  const nested = Math.max(0, removed.size - 1);

  const confirm = () => {
    setDeleting(true);
    void deleteCategory(category.name)
      .then(() => {
        if (nested > 0) {
          toast.success("Категория с подкатегориями удалена", {
            description: "Товары перенесены в «Без категории»",
          });
        } else if (category.totalProducts > 0) {
          toast.success(goodsNote ? "Категория удалена" : "Категория удалена, товары перенесены в «Без категории»");
        } else {
          toast.success("Категория удалена");
        }
        onDeleted(names);
        onClose();
      })
      .catch((error: unknown) => toast.error("Не удалось удалить категорию", { description: String(error) }))
      .finally(() => setDeleting(false));
  };

  let description = "Пустая категория будет удалена.";
  if (nested > 0) {
    description =
      category.totalProducts > 0
        ? `Категория «${category.name}» и её подкатегории (${nested}) будут удалены. Товары (${category.totalProducts}) перейдут в «Без категории».`
        : `Категория «${category.name}» и её подкатегории (${nested}) будут удалены.`;
  } else if (category.totalProducts > 0) {
    description = `Товары категории (${category.totalProducts}) перейдут в «Без категории».`;
  }

  return (
    <DeleteConfirmDialog
      open
      onOpenChange={(next) => {
        if (!next && !deleting) onClose();
      }}
      title={`Удалить категорию «${category.name}»?`}
      description={goodsNote ?? description}
      pending={deleting}
      onConfirm={confirm}
    />
  );
}
