"use client";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ErCanvas } from "@/features/products/ui/er-canvas";

/** The catalogue's ER diagram, opened from the SQL console. */
export function ErDiagramDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[92dvh] w-[96vw] max-w-none flex-col overflow-hidden p-0 sm:max-w-none">
        <DialogHeader className="border-b px-4 py-3">
          <DialogTitle>ER-диаграмма каталога</DialogTitle>
          <DialogDescription>
            Таблицы, ключи и связи. Пунктиром — SQL-представление products; за ним стоят настоящие таблицы.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-auto bg-muted/20">
          <ErCanvas />
        </div>
      </DialogContent>
    </Dialog>
  );
}
