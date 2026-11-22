"use client";

import { useRef, useState } from "react";

import { Download, Upload } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { isPriceFile, type PriceList } from "@/features/prices/domain/contracts";
import { downloadFile, toCsv } from "@/features/prices/domain/export";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { DeletePriceDialog } from "@/features/prices/ui/delete-price-dialog";
import { PricesTable } from "@/features/prices/ui/prices-table";

import { shortDate } from "./format";

/** The price-list side of the catalogue: upload, replace and delete the files the products come from. */
export function PriceListsTab({
  onUpload,
  onShowProducts,
}: {
  onUpload: () => void;
  onShowProducts: (id: string) => void;
}) {
  const lists = usePricesStore((state) => state.priceLists);
  const suppliers = usePricesStore((state) => state.suppliers);
  const replaceFile = usePricesStore((state) => state.replaceFile);
  const removePriceList = usePricesStore((state) => state.removePriceList);
  const [deleting, setDeleting] = useState<PriceList | null>(null);
  // Заменяемый прайс нужен только обработчику выбора файла, поэтому живёт в ref.
  const replacing = useRef<PriceList | null>(null);
  const input = useRef<HTMLInputElement>(null);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted-foreground text-sm">
          Файлы, из которых собран каталог. Нажмите на имя файла, чтобы увидеть его товары в каталоге.
        </p>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => {
              const table = {
                headers: ["Файл", "Поставщик", "Товаров", "Загружен", "Статус"],
                rows: lists.map((list) => [
                  list.file_name,
                  suppliers.find((supplier) => supplier.id === list.supplier_id)?.name ?? "",
                  list.items_count,
                  shortDate(list.uploaded_at),
                  list.status === "ready" ? "Готов" : list.status === "processing" ? "Обрабатывается" : "Ошибка",
                ]),
              };
              downloadFile("Прайсы.csv", toCsv(table), "text/csv;charset=utf-8");
              toast.success("Файл сформирован");
            }}
          >
            <Download />
            Экспорт
          </Button>
          <Button type="button" size="sm" onClick={onUpload}>
            <Upload />
            Загрузить прайс
          </Button>
        </div>
      </div>
      <PricesTable
        priceLists={lists}
        supplierName={(id) => suppliers.find((supplier) => supplier.id === id)?.name ?? ""}
        onOpen={(list) => onShowProducts(list.id)}
        onReplace={(list) => {
          replacing.current = list;
          input.current?.click();
        }}
        onDelete={setDeleting}
      />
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
