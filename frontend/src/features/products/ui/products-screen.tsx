"use client";

import { useEffect, useState } from "react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { UploadDialog } from "@/features/prices/ui/upload-dialog";
import { lazyComponent } from "@/lib/lazy-component";
import { useRouter, useSearchParams } from "@/lib/navigation";

import { useCatalogStore } from "../model/catalog-store";
import { AutomationTab } from "./automation-tab";
import { CatalogTab } from "./catalog-tab";
import { MarkupTab } from "./markup-tab";
import { SourcesTab } from "./sources-tab";
import { SqlTab } from "./sql-tab";

const AnalyticsTab = lazyComponent(
  () => import("./analytics-tab").then((module) => ({ default: module.AnalyticsTab })),
  {
    loading: () => <div className="h-96 animate-pulse rounded-xl border bg-muted/30" />,
  },
);

type TabValue = "catalog" | "analytics" | "sources" | "markup" | "automation" | "sql";

const TAB_VALUES: readonly TabValue[] = ["catalog", "analytics", "sources", "markup", "automation", "sql"];

const tabOf = (raw: string | null): TabValue | null =>
  TAB_VALUES.includes(raw as TabValue) ? (raw as TabValue) : null;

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

  const params = useSearchParams();
  const router = useRouter();
  const requestedTab = tabOf(params.get("tab"));
  const [tab, setTab] = useState<TabValue>(() => requestedTab ?? "catalog");
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    if (requestedTab !== null) setTab(requestedTab);
  }, [requestedTab]);

  const changeTab = (value: TabValue) => {
    setTab(value);
    const next = new URLSearchParams(params);
    next.set("tab", value);
    router.replace(`/app/products?${next.toString()}`, { scroll: false });
  };
  // Запрос на переход к прайсу: новый объект перемонтирует каталог и применяет фильтр заново.
  const [focusList, setFocusList] = useState<{ id: string; nonce: number } | null>(null);

  const showProducts = (id: string) => {
    setFocusList({ id, nonce: Date.now() });
    changeTab("catalog");
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Товары</h1>

      <Tabs value={tab} onValueChange={(value) => changeTab(value as TabValue)} className="gap-4">
        <TabsList variant="line" className="w-auto justify-start overflow-x-auto">
          <TabsTrigger value="sources" className="flex-none px-3">
            Прайсы и поставщики
          </TabsTrigger>
          <TabsTrigger value="catalog" className="flex-none px-3">
            Каталог
          </TabsTrigger>
          <TabsTrigger value="markup" className="flex-none px-3">
            Наценка
          </TabsTrigger>
          <TabsTrigger value="analytics" className="flex-none px-3">
            Аналитика
          </TabsTrigger>
          <TabsTrigger value="automation" className="flex-none px-3">
            Автоматизация
          </TabsTrigger>
          <TabsTrigger value="sql" className="flex-none px-3">
            SQL
          </TabsTrigger>
        </TabsList>

        <TabsContent value="sources" forceMount className="data-[state=inactive]:hidden">
          <SourcesTab onUpload={() => setUploading(true)} onShowProducts={showProducts} />
        </TabsContent>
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
        <TabsContent value="markup" forceMount className="data-[state=inactive]:hidden">
          <MarkupTab onChanged={refreshRows} />
        </TabsContent>
        <TabsContent value="analytics" forceMount className="data-[state=inactive]:hidden">
          {tab === "analytics" ? <AnalyticsTab rows={rows} /> : null}
        </TabsContent>
        <TabsContent value="automation" forceMount className="data-[state=inactive]:hidden">
          <AutomationTab />
        </TabsContent>
        <TabsContent value="sql" forceMount className="data-[state=inactive]:hidden">
          <SqlTab />
        </TabsContent>
      </Tabs>

      <UploadDialog open={uploading} onOpenChange={setUploading} />
    </div>
  );
}
