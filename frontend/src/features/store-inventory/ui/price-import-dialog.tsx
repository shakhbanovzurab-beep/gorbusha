"use client";

import { useRef } from "react";

import { Trash2, Upload, X } from "lucide-react";

import { DeleteConfirmDialog } from "@/components/delete-confirm-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PRICE_FILE_ACCEPT } from "@/features/prices/domain/contracts";
import { DeletePriceDialog } from "@/features/prices/ui/delete-price-dialog";
import { PricesTable } from "@/features/prices/ui/prices-table";

import type { StorePriceList } from "../model/price-import";
import { usePriceLists } from "../model/use-price-lists";
import { PriceListDetailDialog } from "./price-list-detail-dialog";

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
  const state = usePriceLists(open, onImported);
  const uploadInput = useRef<HTMLInputElement>(null);
  const replaceInput = useRef<HTMLInputElement>(null);
  const replacing = useRef<StorePriceList | null>(null);
  const selectedCount = state.lists.filter((item) => state.selected.has(item.id)).length;

  const onReplace = (id: string) => {
    if (state.busy) return;
    const target = state.lists.find((item) => item.id === id);
    if (!target) return;
    replacing.current = target;
    replaceInput.current?.click();
  };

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
            <Button
              type="button"
              size="sm"
              className="shrink-0"
              onClick={() => uploadInput.current?.click()}
              disabled={state.busy}
            >
              <Upload />
              Загрузить прайс
            </Button>
          </div>
        </DialogHeader>

        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pe-1">
          {selectedCount > 0 ? (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/40 px-3 py-2 text-sm">
              <span className="me-auto">
                Выбрано: <span className="font-medium tabular-nums">{selectedCount}</span>
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => state.setBulkDeleting(true)}
                disabled={state.busy}
              >
                <Trash2 />
                Удалить
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => state.toggleAll(false)}
                disabled={state.busy}
              >
                <X />
                Снять выбор
              </Button>
            </div>
          ) : null}

          {state.lists.length === 0 ? (
            <div className="rounded-xl border bg-card p-8 text-center">
              <p className="font-medium">Прайсов пока нет</p>
              <p className="mt-1 text-muted-foreground text-sm">Загрузите файл — товары появятся в «Моих товарах».</p>
            </div>
          ) : (
            <PricesTable
              priceLists={state.lists}
              selection={{
                selected: state.selected,
                onToggle: state.toggle,
                onToggleAll: state.toggleAll,
                selectLabel: "Выбрать прайс",
                selectAllLabel: "Выбрать все прайсы",
              }}
              onOpen={(list) => state.openDetail(list.id)}
              onReplace={(list) => onReplace(list.id)}
              onDelete={(list) => state.setDeleting(list as StorePriceList)}
            />
          )}
        </div>

        <input
          ref={uploadInput}
          type="file"
          multiple
          accept={PRICE_FILE_ACCEPT}
          aria-label="Файл прайса"
          className="sr-only"
          tabIndex={-1}
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = "";
            void state.importFiles(files);
          }}
        />
        <input
          ref={replaceInput}
          type="file"
          accept={PRICE_FILE_ACCEPT}
          aria-label="Новый файл прайса"
          className="sr-only"
          tabIndex={-1}
          onChange={(event) => {
            const file = event.target.files?.[0];
            const target = replacing.current;
            event.target.value = "";
            replacing.current = null;
            if (file && target) void state.importFiles([file], target);
          }}
        />

        <DeletePriceDialog
          priceList={state.deleting}
          onClose={() => state.setDeleting(null)}
          onConfirm={(list) => state.removeOne(list.id)}
        />
        <DeleteConfirmDialog
          open={state.bulkDeleting}
          onOpenChange={state.setBulkDeleting}
          title="Удалить выбранные прайсы?"
          description={`Прайсы и товары, которые не остались в других прайсах, исчезнут из «Моих товаров». Выбрано: ${selectedCount}.`}
          pending={state.busy}
          onConfirm={state.removeSelected}
        />
        <PriceListDetailDialog
          detail={state.opening}
          onOpenChange={(next) => (next ? undefined : state.setOpening(null))}
        />
      </DialogContent>
    </Dialog>
  );
}
