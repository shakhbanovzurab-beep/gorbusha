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
      <DialogContent className="flex max-h-[90dvh] flex-col gap-3 overflow-hidden sm:max-w-4xl">
        <DialogHeader className="pe-7">
          <DialogTitle>Импорт прайсов</DialogTitle>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <DialogDescription className="min-w-0 flex-1">
              <span className="block">Загрузите прайс в любом виде: Excel, CSV, PDF или документ.</span>
              <span className="block">Платформа сама разберёт листы, найдёт товары и обновит каталог.</span>
            </DialogDescription>
            <Button type="button" size="sm" className="shrink-0" onClick={onUpload}>
              <Upload />
              Загрузить прайс
            </Button>
          </div>
        </DialogHeader>
        <div className="min-h-0 flex-1 overflow-y-auto pe-1">
          <PriceListsTab onUpload={onUpload} onShowProducts={onShowProducts} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
