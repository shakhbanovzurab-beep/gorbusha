"use client";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import { PriceListsTab } from "./price-lists-tab";

/** The store's price-list import and replacement dialog, shaped like /app. */
export function PriceImportDialog({
  open,
  onOpenChange,
  onImported,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImported: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Импорт прайсов</DialogTitle>
          <DialogDescription>
            <span className="block">Загрузите прайс в любом виде: Excel, CSV, PDF или документ.</span>
            <span className="block">Платформа сама разберёт листы, найдёт товары и обновит каталог.</span>
          </DialogDescription>
        </DialogHeader>
        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pe-1">
          <PriceListsTab key={open ? "open" : "closed"} open={open} onImported={onImported} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
