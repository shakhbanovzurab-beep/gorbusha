"use client";

import type { ReactNode } from "react";

import { FolderInput, FolderPlus, MoreVertical, Package, Pencil, Percent, Trash2 } from "lucide-react";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { contextKit, dropdownKit, type MenuKit } from "@/components/menu-kit";
import { Button } from "@/components/ui/button";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

import type { ProductCategory } from "../model/categories";

export type CategoryAction = "subcategory" | "rename" | "move" | "markup" | "stock" | "delete";

interface MenuProps {
  category: ProductCategory;
  onAction: (action: CategoryAction, category: ProductCategory) => void;
}

function CategoryMenuItems({ category, onAction, kit }: MenuProps & { kit: MenuKit }) {
  const empty = category.totalProducts === 0;
  return (
    <>
      <kit.Item onSelect={() => onAction("subcategory", category)}>
        <FolderPlus />
        Добавить подкатегорию
      </kit.Item>
      <kit.Item onSelect={() => onAction("rename", category)}>
        <Pencil />
        Переименовать
      </kit.Item>
      <kit.Separator />
      <kit.Item disabled={empty} onSelect={() => onAction("move", category)}>
        <FolderInput />
        Переместить товары
      </kit.Item>
      <kit.Item disabled={empty} onSelect={() => onAction("markup", category)}>
        <Percent />
        Установить наценку
      </kit.Item>
      <kit.Item disabled={empty} onSelect={() => onAction("stock", category)}>
        <Package />
        Изменить остаток
      </kit.Item>
      <kit.Separator />
      <kit.Item variant="destructive" onSelect={() => onAction("delete", category)}>
        <Trash2 />
        Удалить
      </kit.Item>
    </>
  );
}

/** Кнопка «⋮»: те же действия, что в контекстном меню категории, для касания и клавиатуры. */
export function CategoryActionsButton({ category, onAction }: MenuProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={`Действия с категорией ${category.name}`}>
          <MoreVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-56" align="end">
        <CategoryMenuItems category={category} onAction={onAction} kit={dropdownKit} />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Правая кнопка мыши по строке категории открывает меню её действий. */
export function CategoryContextMenu({ category, onAction, children }: MenuProps & { children: ReactNode }) {
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-56">
        <CategoryMenuItems category={category} onAction={onAction} kit={contextKit} />
      </ContextMenuContent>
    </ContextMenu>
  );
}
