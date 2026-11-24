"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Upload } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { isPriceFile, type PriceList } from "@/features/prices/domain/contracts";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { DeletePriceDialog } from "@/features/prices/ui/delete-price-dialog";
import { PricesTable } from "@/features/prices/ui/prices-table";

import { PriceBulkBar, PriceBulkDeleteDialog } from "./price-bulk-bar";

/** The price-list side of the catalogue: upload, replace and delete the files the products come from. */
export function PriceListsTab({
  supplierId = null,
  onUpload,
  onShowProducts,
}: {
  supplierId?: string | null;
  onUpload: () => void;
  onShowProducts: (id: string) => void;
}) {
  const lists = usePricesStore((state) => state.priceLists);
  const suppliers = usePricesStore((state) => state.suppliers);
  const replaceFile = usePricesStore((state) => state.replaceFile);
  const refreshPriceList = usePricesStore((state) => state.refreshPriceList);
  const removePriceList = usePricesStore((state) => state.removePriceList);
  const [deleting, setDeleting] = useState<PriceList | null>(null);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [bulkDeleting, setBulkDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  // Заменяемый прайс нужен только обработчику выбора файла, поэтому живёт в ref.
  const replacing = useRef<PriceList | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const visible = useMemo(
    () => (supplierId ? lists.filter((list) => list.supplier_id === supplierId) : lists),
    [lists, supplierId],
  );
  const chosen = visible.filter((list) => selected.has(list.id));
  const supplierName = suppliers.find((supplier) => supplier.id === supplierId)?.name ?? null;

  // После удаления, перезагрузки или смены поставщика снимаем выделение с невидимых строк.
  useEffect(() => {
    setSelected((current) => {
      const ids = new Set(visible.map((list) => list.id));
      const next = new Set([...current].filter((id) => ids.has(id)));
      return next.size === current.size ? current : next;
    });
  }, [visible]);

  const toggle = (id: string, on: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  const refreshChosen = async () => {
    const listsToRefresh = chosen.filter((list) => list.status !== "processing");
    setBusy(true);
    const results = await Promise.allSettled(listsToRefresh.map((list) => refreshPriceList(list.id)));
    setBusy(false);
    const done = results.filter((result) => result.status === "fulfilled").length;
    const failed = results.length - done;
    if (done > 0) toast.success(`Отправлено на обновление: ${done}`);
    if (failed > 0) toast.error(`Не удалось обновить: ${failed}`);
    setSelected(new Set());
  };

  const deleteChosen = async () => {
    setBulkDeleting(false);
    setBusy(true);
    const results = await Promise.allSettled(chosen.map((list) => removePriceList(list.id)));
    setBusy(false);
    const done = results.filter((result) => result.status === "fulfilled").length;
    const failed = results.length - done;
    if (done > 0) toast.success(`Удалено прайсов: ${done}`);
    if (failed > 0) toast.error(`Не удалось удалить: ${failed}`);
    setSelected(new Set());
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted-foreground text-sm">
          {supplierName
            ? `Прайсы поставщика «${supplierName}». Нажмите на имя файла, чтобы увидеть его товары в каталоге.`
            : "Файлы, из которых собран каталог. Нажмите на имя файла, чтобы увидеть его товары в каталоге."}
        </p>
        <Button type="button" size="sm" onClick={onUpload}>
          <Upload />
          Загрузить прайс
        </Button>
      </div>
      {selected.size > 0 ? (
        <PriceBulkBar
          count={selected.size}
          busy={busy}
          onRefresh={() => void refreshChosen()}
          onDelete={() => setBulkDeleting(true)}
          onClear={() => setSelected(new Set())}
        />
      ) : null}
      {visible.length === 0 ? (
        <div className="rounded-xl border bg-card p-8 text-center">
          <p className="font-medium">
            {supplierName ? `У поставщика «${supplierName}» пока нет прайсов` : "Прайсов пока нет"}
          </p>
          <p className="mt-1 text-muted-foreground text-sm">Загрузите файл — товары появятся в каталоге.</p>
          <Button type="button" size="sm" className="mt-4" onClick={onUpload}>
            <Upload />
            Загрузить прайс
          </Button>
        </div>
      ) : (
        <PricesTable
          priceLists={visible}
          selection={{
            selected,
            onToggle: toggle,
            onToggleAll: (on) => setSelected(on ? new Set(visible.map((list) => list.id)) : new Set()),
            selectLabel: "Выбрать прайс",
            selectAllLabel: "Выбрать все прайсы",
          }}
          supplierName={(id) => suppliers.find((supplier) => supplier.id === id)?.name ?? ""}
          onOpen={(list) => onShowProducts(list.id)}
          onReplace={(list) => {
            replacing.current = list;
            input.current?.click();
          }}
          onDelete={setDeleting}
        />
      )}
      <input
        ref={input}
        type="file"
        accept=".xlsx,.xls,.csv"
        aria-label="Файл прайса"
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0];
          const target = replacing.current;
          event.target.value = "";
          if (!file || !target) return;
          if (!isPriceFile(file.name)) {
            toast.error("Поддерживаются только файлы XLSX, XLS и CSV");
            return;
          }
          void replaceFile(target.id, file).catch(() => toast.error("Не удалось заменить прайс"));
          toast.success("Файл отправлен на обработку");
          replacing.current = null;
        }}
      />
      <PriceBulkDeleteDialog
        count={chosen.length}
        open={bulkDeleting}
        onOpenChange={setBulkDeleting}
        onConfirm={() => void deleteChosen()}
      />
      <DeletePriceDialog
        priceList={deleting}
        onClose={() => setDeleting(null)}
        onConfirm={(list) => {
          void removePriceList(list.id).catch(() => toast.error("Не удалось удалить прайс"));
          toast.success("Прайс удалён");
          setDeleting(null);
        }}
      />
    </div>
  );
}
