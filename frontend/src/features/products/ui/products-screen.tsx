"use client";

import { useEffect, useState } from "react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { UploadDialog } from "@/features/prices/ui/upload-dialog";
import { lazyComponent } from "@/lib/lazy-component";
import { useRouter, useSearchParams } from "@/lib/navigation";

import { useCatalogStore } from "../model/catalog-store";
import { CatalogTab } from "./catalog-tab";
import { ImportDialog } from "./import-dialog";

const AnalyticsTab = lazyComponent(
  () => import("./analytics-tab").then((module) => ({ default: module.AnalyticsTab })),
  {
    loading: () => <div className="h-96 animate-pulse rounded-xl border bg-muted/30" />,
  },
);

type TabValue = "catalog" | "analytics";

const TAB_VALUES: readonly TabValue[] = ["catalog", "analytics"];

const tabOf = (raw: string | null): TabValue | null =>
  TAB_VALUES.includes(raw as TabValue) ? (raw as TabValue) : null;

/** The products centre: one catalogue over every price list, its analytics, imports and exports. */
export function ProductsScreen() {
  const suppliers = usePricesStore((state) => state.suppliers);
  const load = usePricesStore((state) => state.load);
  const rows = useCatalogStore((state) => state.rows);
  const loadCatalog = useCatalogStore((state) => state.load);
  const refreshRows = useCatalogStore((state) => state.refresh);
  const updateRow = useCatalogStore((state) => state.updateRow);
  const catalogRevision = usePricesStore((state) => state.catalogRevision);

  useEffect(() => {
    void load().catch(() => undefined);
    void loadCatalog().catch(() => undefined);
  }, [load, loadCatalog]);

  useEffect(() => {
    if (catalogRevision === 0) return;
    void refreshRows().catch(() => undefined);
  }, [catalogRevision, refreshRows]);

  const params = useSearchParams();
  const router = useRouter();
  const tab = tabOf(params.get("tab")) ?? "catalog";
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);

  const changeTab = (value: TabValue) => {
    const next = new URLSearchParams(params);
    next.set("tab", value);
    router.replace(`/app/products?${next.toString()}`, { scroll: false });
  };
  // Запрос на переход к прайсу: новый объект перемонтирует каталог и применяет фильтр заново.
  const [focusList, setFocusList] = useState<{ id: string; nonce: number } | null>(null);

  const showProducts = (id: string) => {
    setFocusList({ id, nonce: Date.now() });
    setImporting(false);
    changeTab("catalog");
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Товары</h1>

      <Tabs value={tab} onValueChange={(value) => changeTab(value as TabValue)} className="gap-4">
        <TabsList variant="line" className="w-auto justify-start overflow-x-auto">
          <TabsTrigger value="catalog" className="flex-none px-3">
            Каталог
          </TabsTrigger>
          <TabsTrigger value="analytics" className="flex-none px-3">
            Аналитика
          </TabsTrigger>
        </TabsList>

        <TabsContent value="catalog" forceMount className="data-[state=inactive]:hidden">
          <CatalogTab
            key={focusList ? `${focusList.id}:${focusList.nonce}` : "all"}
            rows={rows}
            suppliers={suppliers}
            focusListId={focusList?.id ?? null}
            onImport={() => setImporting(true)}
            onUpload={() => setUploading(true)}
            onRefresh={refreshRows}
            onRowUpdated={updateRow}
          />
        </TabsContent>
        <TabsContent value="analytics" forceMount className="data-[state=inactive]:hidden">
          {tab === "analytics" ? <AnalyticsTab rows={rows} /> : null}
        </TabsContent>
      </Tabs>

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
