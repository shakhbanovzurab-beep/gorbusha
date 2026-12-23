"use client";

import { useCallback, useEffect, useState } from "react";

import { toast } from "sonner";

import { ListLoadFailed } from "@/components/list-load-state";
import { useLiveData } from "@/hooks/use-live-data";

import type { SupplierProfile } from "../domain/supplier";
import { listMarket, listMarketSuppliers, marketChanged } from "../model/market-api";
import type { StoreProductRow } from "../model/products";
import { SupplierDirectoryBody } from "./supplier-directory-body";
import { SupplierSheet } from "./supplier-sheet";

/** Справочник поставщиков и рыночные строки одной пачкой. */
async function loadDirectory(): Promise<{ directory: SupplierProfile[]; market: StoreProductRow[] }> {
  const [directory, market] = await Promise.all([listMarketSuppliers(), listMarket()]);
  return { directory, market };
}

/** The real supplier directory of the platform, loaded from the market and kept live in place. */
export function SuppliersScreen() {
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [rows, setRows] = useState<StoreProductRow[]>([]);
  const [state, setState] = useState<"loading" | "failed" | "ready">("loading");
  const [selected, setSelected] = useState<SupplierProfile | null>(null);

  const load = useCallback(() => {
    return loadDirectory()
      .then(({ directory, market }) => {
        setSuppliers(directory);
        setRows(market);
        setSelected((current) => (current ? (directory.find((item) => item.id === current.id) ?? null) : null));
        setState("ready");
      })
      .catch(() => {
        // Загруженный раньше справочник остаётся на экране, о сбое сверки говорит тост.
        setState((current) => (current === "ready" ? current : "failed"));
        toast.error("Не удалось загрузить поставщиков");
      });
  }, []);

  useEffect(() => {
    // Начальная загрузка: состояние приходит из сети, а не вычисляется из props.
    // react-doctor-disable-next-line react-hooks-js/set-state-in-effect
    void load();
  }, [load]);

  // Свежие прайсы и новые поставщики приходят на место старых без спиннера: справочник не мигает.
  useLiveData(["catalog"], () => {
    marketChanged();
    return load();
  });
  const retry = () => {
    setState("loading");
    return load();
  };

  const sheetProducts = selected
    ? [
        ...new Map(
          rows
            .filter((row) => row.best.supplierId === selected.id)
            .map((row) => [
              row.product.key,
              {
                key: row.product.key,
                name: row.product.name,
                category: row.product.category,
                price: row.price,
                stock: row.stock,
                sku: row.best.sku,
              },
            ]),
        ).values(),
      ]
    : [];

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6">
      <h1 className="sr-only">Поставщики</h1>

      {state === "failed" ? (
        <ListLoadFailed title="Не удалось загрузить поставщиков" onRetry={retry} />
      ) : (
        <SupplierDirectoryBody loading={state === "loading"} suppliers={suppliers} onOpen={setSelected} />
      )}

      <SupplierSheet supplier={selected} products={sheetProducts} onClose={() => setSelected(null)} />
    </div>
  );
}
