"use client";

import { useEffect, useState } from "react";

import { ListLoadFailed, ListLoading } from "@/components/list-load-state";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { UploadDialog } from "@/features/prices/ui/upload-dialog";
import { useLiveData } from "@/hooks/use-live-data";

import { useCatalogStore } from "../model/catalog-store";
import { CatalogTab } from "./catalog-tab";
import { ImportDialog } from "./import-dialog";

/** The products centre: one catalogue over every price list, imports and exports. */
export function ProductsScreen() {
  const load = usePricesStore((state) => state.load);
  const rows = useCatalogStore((state) => state.rows);
  const loaded = useCatalogStore((state) => state.loaded);
  const failed = useCatalogStore((state) => state.failed);
  const loadCatalog = useCatalogStore((state) => state.load);
  const refreshRows = useCatalogStore((state) => state.refresh);
  const updateRow = useCatalogStore((state) => state.updateRow);
  const syncRows = useCatalogStore((state) => state.sync);
  const catalogRevision = usePricesStore((state) => state.catalogRevision);

  useEffect(() => {
    void load().catch(() => undefined);
    void loadCatalog().catch(() => undefined);
  }, [load, loadCatalog]);

  // Каталог и прайсы, изменённые в другой вкладке или действием Leo, приходят на место без перезагрузки.
  useLiveData(["catalog"], () => Promise.all([load(), syncRows()]));

  useEffect(() => {
    if (catalogRevision === 0) return;
    void refreshRows().catch(() => undefined);
  }, [catalogRevision, refreshRows]);

  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  // Запрос на переход к прайсу: новый объект перемонтирует каталог и применяет фильтр заново.
  const [focusList, setFocusList] = useState<{ id: string; nonce: number } | null>(null);

  const showProducts = (id: string) => {
    setFocusList({ id, nonce: Date.now() });
    setImporting(false);
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6">
      <h1 className="sr-only">Товары</h1>

      {!loaded && failed && (
        <ListLoadFailed title="Не удалось загрузить каталог" onRetry={() => refreshRows().catch(() => undefined)} />
      )}
      {!loaded && !failed && <ListLoading label="Загружаем каталог…" />}
      {loaded && (
        <CatalogTab
          key={focusList ? `${focusList.id}:${focusList.nonce}` : "all"}
          rows={rows}
          focusListId={focusList?.id ?? null}
          onImport={() => setImporting(true)}
          onUpload={() => setUploading(true)}
          onRowUpdated={updateRow}
        />
      )}

      <ImportDialog
        open={importing}
        onOpenChange={setImporting}
        onUpload={() => setUploading(true)}
        onShowProducts={showProducts}
      />
      <UploadDialog open={uploading} onOpenChange={setUploading} />
    </div>
  );
}
