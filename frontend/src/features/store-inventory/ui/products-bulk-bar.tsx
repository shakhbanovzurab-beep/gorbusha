"use client";

import { CheckSquare, Pencil, Trash2, X } from "lucide-react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { integer } from "@/features/store-portal/domain/format";

/** The bar above the table while products are selected. */
export function ProductsBulkBar({
  count,
  pending,
  onEdit,
  onDelete,
  onClear,
}: {
  count: number;
  pending: boolean;
  onEdit: () => void;
  onDelete: () => void;
  onClear: () => void;
}) {
  return (
    <div className="fixed bottom-4 left-1/2 z-50 flex w-[min(42rem,calc(100vw-2rem))] -translate-x-1/2 flex-wrap items-center gap-2 rounded-xl border bg-popover px-3 py-2 shadow-lg">
      <span className="flex items-center gap-2 font-medium text-sm">
        <CheckSquare className="size-4 text-muted-foreground" aria-hidden="true" />
        Выбрано: {integer(count)}
      </span>
      <div className="ms-auto flex items-center gap-2">
        <Button type="button" size="sm" variant="outline" onClick={onEdit} disabled={pending}>
          <Pencil data-icon="inline-start" />
          Изменить
        </Button>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button type="button" size="sm" variant="outline" disabled={pending}>
              <Trash2 data-icon="inline-start" />
              Удалить
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Удалить выбранные товары?</AlertDialogTitle>
              <AlertDialogDescription>
                Ручные товары будут удалены, закупленные исчезнут из «Моих товаров». История заказов сохранится.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={pending}>Отмена</AlertDialogCancel>
              <AlertDialogAction
                variant="destructive"
                disabled={pending}
                onClick={(event) => {
                  event.preventDefault();
                  onDelete();
                }}
              >
                Удалить
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label="Снять выбор"
          onClick={onClear}
          disabled={pending}
        >
          <X />
        </Button>
      </div>
    </div>
  );
}
