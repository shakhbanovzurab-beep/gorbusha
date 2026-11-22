"use client";

import { useMemo, useState } from "react";

import { Store } from "lucide-react";

import { Button } from "@/components/ui/button";

import { DEMO_STORES, STORE_CITIES } from "../data/demo-stores";
import type { Store as StoreModel } from "../domain/store";
import { EMPTY_STORE_FILTERS, filterStores, type StoreFilters } from "../model/filters";
import { StoreSheet } from "./store-sheet";
import { StoresStats } from "./stores-stats";
import { StoresTable } from "./stores-table";
import { StoresToolbar } from "./stores-toolbar";

/** The registered shops — our clients on the platform. */
export function StoresScreen() {
  const [filters, setFilters] = useState<StoreFilters>(EMPTY_STORE_FILTERS);
  const [selected, setSelected] = useState<StoreModel | null>(null);
  const visible = useMemo(() => filterStores(DEMO_STORES, filters), [filters]);
  const reset = () => setFilters(EMPTY_STORE_FILTERS);

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Магазины</h1>

      <StoresStats stores={DEMO_STORES} />

      <div className="flex flex-col gap-3">
        <StoresToolbar
          filters={filters}
          onChange={setFilters}
          stores={DEMO_STORES}
          found={visible.length}
          cities={STORE_CITIES}
        />

        {visible.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <Store className="size-8 text-muted-foreground" aria-hidden="true" />
            <div>
              <p className="font-medium">Магазины не найдены</p>
              <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
            </div>
            <Button type="button" variant="outline" onClick={reset}>
              Сбросить фильтры
            </Button>
          </div>
        ) : (
          <StoresTable stores={visible} onOpen={setSelected} />
        )}
      </div>

      <StoreSheet store={selected} onOpenChange={(open) => (open ? undefined : setSelected(null))} />
    </div>
  );
}
