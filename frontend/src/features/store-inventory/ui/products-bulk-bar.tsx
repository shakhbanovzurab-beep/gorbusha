"use client";

import { Pencil, Trash2 } from "lucide-react";

import { BulkSelectionBar } from "@/components/bulk-selection-bar";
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

/** The floating bar above the table while products are selected. */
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
    <BulkSelectionBar count={count} pending={pending} onClear={onClear}>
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
              Ручные товары будут удалены, закупленные исчезнут из «Моих товаров», товары поставщиков перестанут
              транслироваться. История заказов сохранится.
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
    </BulkSelectionBar>
  );
}
