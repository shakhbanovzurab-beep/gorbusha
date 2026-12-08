"use client";

import { Pencil, Trash2, X } from "lucide-react";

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
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-muted/30 px-3 py-2">
      <p className="font-medium text-sm">Выбрано: {integer(count)}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" size="sm" onClick={onEdit} disabled={pending}>
          <Pencil />
          Изменить
        </Button>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="text-destructive hover:text-destructive"
              disabled={pending}
            >
              <Trash2 />
              Удалить
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Удалить выбранные товары?</AlertDialogTitle>
              <AlertDialogDescription>
                Ручные товары будут удалены. У закупок сбросятся настройки; сами закупки останутся в истории.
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
        <Button type="button" size="sm" variant="ghost" onClick={onClear} disabled={pending}>
          <X />
          Снять выбор
        </Button>
      </div>
    </div>
  );
}
