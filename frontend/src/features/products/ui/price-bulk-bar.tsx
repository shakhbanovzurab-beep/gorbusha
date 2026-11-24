"use client";

import { RefreshCw, Trash2, X } from "lucide-react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

/** The actions over the checked price lists: re-parse them, delete them or drop the selection. */
export function PriceBulkBar({
  count,
  busy,
  onRefresh,
  onDelete,
  onClear,
}: {
  count: number;
  busy: boolean;
  onRefresh: () => void;
  onDelete: () => void;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-muted/40 px-3 py-2">
      <span className="me-auto text-sm">
        Выбрано: <span className="font-medium tabular-nums">{count}</span>
      </span>
      <Button type="button" size="sm" variant="outline" onClick={onRefresh} disabled={busy}>
        <RefreshCw />
        Обновить
      </Button>
      <Button type="button" size="sm" variant="outline" onClick={onDelete} disabled={busy}>
        <Trash2 />
        Удалить
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={onClear} disabled={busy}>
        <X />
        Снять выделение
      </Button>
    </div>
  );
}

/** Asks before several price lists and their products leave the account. */
export function PriceBulkDeleteDialog({
  count,
  open,
  onOpenChange,
  onConfirm,
}: {
  count: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
}) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Удалить выбранные прайсы?</AlertDialogTitle>
          <AlertDialogDescription>
            {count === 1 ? "Прайс и его предложения" : `${count} прайса и их предложения`} исчезнут из каталога. Товары,
            которые остались в других прайсах, сохранятся.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Отмена</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={onConfirm}>
            Удалить
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
