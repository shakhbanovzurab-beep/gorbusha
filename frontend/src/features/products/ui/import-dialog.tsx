"use client";

import { Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import { PriceListsTab } from "./price-lists-tab";

/** The import section moved inside the catalogue: the price lists and their upload in one dialog. */
export function ImportDialog({
  open,
  onOpenChange,
  onUpload,
  onShowProducts,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onUpload: () => void;
  onShowProducts: (id: string) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Импорт прайсов</DialogTitle>
          <DialogDescription>
            Загрузите прайс в любом виде: Excel, CSV, PDF или документ. Платформа сама разберёт листы, найдёт товары и
            обновит каталог.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-muted-foreground text-sm">Источник — ваш аккаунт поставщика: отдельное поле не нужно.</p>
          <Button type="button" size="sm" onClick={onUpload}>
            <Upload />
            Загрузить прайс
          </Button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto pe-1">
          <PriceListsTab onUpload={onUpload} onShowProducts={onShowProducts} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
