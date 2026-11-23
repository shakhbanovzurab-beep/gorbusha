"use client";

import { useEffect, useState } from "react";

import { Percent, Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { UploadDialog } from "@/features/prices/ui/upload-dialog";

import { useCatalogStore } from "../model/catalog-store";
import { AutomationTab } from "./automation-tab";
import { CatalogTab } from "./catalog-tab";
import { MarkupTab } from "./markup-tab";
import { PriceListsTab } from "./price-lists-tab";
import { SqlTab } from "./sql-tab";

type TabValue = "catalog" | "prices" | "markup" | "sql" | "automation";

/** The products centre: one catalogue over every price list, markups, exports, SQL and automation. */
export function ProductsScreen() {
  const lists = usePricesStore((state) => state.priceLists);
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

  const [tab, setTab] = useState<TabValue>("catalog");
  const [uploading, setUploading] = useState(false);
  // Запрос на переход к прайсу: новый объект перемонтирует каталог и применяет фильтр заново.
  const [focusList, setFocusList] = useState<{ id: string; nonce: number } | null>(null);

  const showProducts = (id: string) => {
    setFocusList({ id, nonce: Date.now() });
    setTab("catalog");
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Товары</h1>

      <Tabs value={tab} onValueChange={(value) => setTab(value as TabValue)} className="gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TabsList variant="line" className="w-auto justify-start overflow-x-auto">
            <TabsTrigger value="catalog" className="flex-none px-3">
              Каталог
            </TabsTrigger>
            <TabsTrigger value="prices" className="flex-none px-3">
              Прайсы
            </TabsTrigger>
            <TabsTrigger value="markup" className="flex-none px-3">
              Наценки
            </TabsTrigger>
            <TabsTrigger value="sql" className="flex-none px-3">
              SQL
            </TabsTrigger>
            <TabsTrigger value="automation" className="flex-none px-3">
              Автоматизация
            </TabsTrigger>
          </TabsList>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" onClick={() => setTab("markup")}>
              <Percent />
              Наценки
            </Button>
            <Button type="button" onClick={() => setUploading(true)}>
              <Upload />
              Импорт прайсов
            </Button>
          </div>
        </div>

        <TabsContent value="catalog" forceMount className="data-[state=inactive]:hidden">
          <CatalogTab
            key={focusList ? `${focusList.id}:${focusList.nonce}` : "all"}
            rows={rows}
            suppliers={suppliers}
            priceLists={lists}
            focusListId={focusList?.id ?? null}
            onUpload={() => setUploading(true)}
            onRefresh={refreshRows}
            onRowUpdated={updateRow}
          />
        </TabsContent>
        <TabsContent value="prices" forceMount className="data-[state=inactive]:hidden">
          <PriceListsTab onUpload={() => setUploading(true)} onShowProducts={showProducts} />
        </TabsContent>
        <TabsContent value="markup" forceMount className="data-[state=inactive]:hidden">
          <MarkupTab rows={rows} onChanged={refreshRows} />
        </TabsContent>
        <TabsContent value="sql" forceMount className="data-[state=inactive]:hidden">
          <SqlTab />
        </TabsContent>
        <TabsContent value="automation" forceMount className="data-[state=inactive]:hidden">
          <AutomationTab />
        </TabsContent>
      </Tabs>

      <UploadDialog open={uploading} onOpenChange={setUploading} />
    </div>
  );
}
