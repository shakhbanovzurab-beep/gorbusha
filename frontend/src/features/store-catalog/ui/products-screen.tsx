"use client";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useRouter, useSearchParams } from "@/lib/navigation";

import { CatalogTab } from "./catalog-tab";
import { StoreMarkupTab } from "./markup-tab";
import { StoreSqlTab } from "./sql-tab";

type TabValue = "catalog" | "markup" | "sql";
const TABS: readonly TabValue[] = ["catalog", "markup", "sql"];

/** The market: catalogue, markup and the read-only SQL console. */
export function ProductsScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const raw = params.get("tab");
  const tab: TabValue = TABS.includes(raw as TabValue) ? (raw as TabValue) : "catalog";

  const changeTab = (value: TabValue) => {
    const next = new URLSearchParams(params);
    next.set("tab", value);
    router.replace(`/store/products?${next.toString()}`, { scroll: false });
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Каталог</h1>

      <Tabs value={tab} onValueChange={(value) => changeTab(value as TabValue)} className="gap-4">
        <TabsList variant="line" className="w-auto justify-start overflow-x-auto">
          <TabsTrigger value="catalog" className="flex-none px-3">
            Каталог
          </TabsTrigger>
          <TabsTrigger value="markup" className="flex-none px-3">
            Наценка
          </TabsTrigger>
          <TabsTrigger value="sql" className="flex-none px-3">
            SQL
          </TabsTrigger>
        </TabsList>

        <TabsContent value="catalog" forceMount className="data-[state=inactive]:hidden">
          <CatalogTab />
        </TabsContent>
        <TabsContent value="markup" forceMount className="data-[state=inactive]:hidden">
          <StoreMarkupTab />
        </TabsContent>
        <TabsContent value="sql" forceMount className="data-[state=inactive]:hidden">
          <StoreSqlTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
