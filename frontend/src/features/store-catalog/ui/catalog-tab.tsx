"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { PackageSearch } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useStoreOrdersStore } from "@/features/store-orders/model/store";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useSearchParams } from "@/lib/navigation";

import { NO_MARKUP } from "../domain/markup";
import { listMarket } from "../model/market-api";
import { brandOptions, countryOptions, withStoreMarkup } from "../model/market-view";
import { useStoreMarkup } from "../model/markup";
import {
  availableForOrder,
  EMPTY_STORE_PRODUCT_FILTERS,
  type StoreProductFilters,
  type StoreProductRow,
  type StoreProductSort,
  supplierOptions,
  visibleStoreRows,
} from "../model/products";
import { CatalogOrder } from "./catalog-order";
import { CatalogOverlays } from "./catalog-overlays";
import { rowToOrderItem } from "./product-order";
import { ProductsBulkBar } from "./products-bulk-bar";
import { ProductsResults } from "./products-results";
import { ProductsStats } from "./products-stats";
import { ProductsToolbar } from "./products-toolbar";

/** The market page: every supplier's goods, marked up, filtered and selected for a purchase draft. */
export function CatalogTab() {
  const [rows, setRows] = useState<StoreProductRow[]>([]);
  const addItems = useStoreOrdersStore((state) => state.addItems);
  const markupQuery = useStoreMarkup();
  const markup = markupQuery.data ?? NO_MARKUP;
  const params = useSearchParams();
  const initialSupplier = params.get("supplier");
  const initialQuery = params.get("q") ?? "";
  const [filters, setFilters] = useState<StoreProductFilters>({
    ...EMPTY_STORE_PRODUCT_FILTERS,
    query: initialQuery,
    suppliers: initialSupplier ? [initialSupplier] : [],
  });
  const [sort, setSort] = useState<StoreProductSort>("name");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [bulkQuantity, setBulkQuantity] = useState(1);
  const [limit, setLimit] = useState(100);
  const [overlapsOpen, setOverlapsOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [selectedRow, setSelectedRow] = useState<StoreProductRow | null>(null);
  const loadId = useRef(0);

  const refresh = useCallback(() => {
    const id = ++loadId.current;
    let first = true;
    void listMarket(100, (page) => {
      if (id !== loadId.current) return;
      // Ветка первого ответа не должна жить внутри state-updater: React может выполнить
      // updater позже, когда `first` уже сброшен, и тогда два ответа складываются вдвое.
      if (first) {
        first = false;
        setRows(page);
        return;
      }
      setRows((current) => [...current, ...page]);
    }).catch(() => undefined);
  }, []);
  useEffect(() => {
    refresh();
  }, [refresh]);
  useRefreshOnFocus(refresh);

  const marked = useMemo(() => withStoreMarkup(rows, markup), [rows, markup]);
  const suppliers = useMemo(() => supplierOptions(marked), [marked]);
  const brands = useMemo(() => brandOptions(marked), [marked]);
  const countries = useMemo(() => countryOptions(marked), [marked]);
  const visible = useMemo(() => visibleStoreRows(marked, filters, sort), [marked, filters, sort]);
  const shown = useMemo(() => visible.slice(0, limit), [visible, limit]);
  const selectedRows = useMemo(() => marked.filter((row) => selected.has(row.rowKey)), [marked, selected]);

  const changeFilters = (next: StoreProductFilters) => {
    setFilters(next);
    setSelected(new Set());
    setLimit(100);
  };
  const toggle = (key: string, checked: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  const toggleAllShown = (checked: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      for (const row of visible) {
        if (!availableForOrder(row)) continue;
        if (checked) next.add(row.rowKey);
        else next.delete(row.rowKey);
      }
      return next;
    });
  const orderableShown = visible.filter(availableForOrder);
  const allShownSelected = orderableShown.length > 0 && orderableShown.every((row) => selected.has(row.rowKey));

  const addRow = (row: StoreProductRow, quantity: number) => {
    void addItems([rowToOrderItem(row, quantity)])
      .then(() => toast.success(`Добавлено ${quantity} шт. · ${row.best.supplierName}`))
      .catch((error: unknown) => toast.error("Не удалось добавить в заказ", { description: String(error) }));
  };
  const addSelected = () => {
    const chosen = visible.filter((row) => selected.has(row.rowKey) && availableForOrder(row));
    if (chosen.length === 0) {
      toast.error("Выбранные товары закончились");
      return;
    }
    void addItems(chosen.map((row) => rowToOrderItem(row, bulkQuantity)))
      .then(() => {
        toast.success(`Добавлено позиций: ${chosen.length}`);
        setSelected(new Set());
      })
      .catch((error: unknown) => toast.error("Не удалось добавить в заказ", { description: String(error) }));
  };

  return (
    <div className="flex flex-col gap-3">
      <ProductsStats rows={marked} />
      <ProductsToolbar
        filters={filters}
        onChange={changeFilters}
        sort={sort}
        onSortChange={setSort}
        suppliers={suppliers}
        brands={brands}
        countries={countries}
        onOverlaps={() => setOverlapsOpen(true)}
        onExport={() => setExportOpen(true)}
      />

      <ProductsBulkBar
        count={selected.size}
        quantity={bulkQuantity}
        onQuantityChange={setBulkQuantity}
        onAdd={addSelected}
        onClear={() => setSelected(new Set())}
      />

      {visible.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
          <PackageSearch className="size-8 text-muted-foreground" aria-hidden="true" />
          <div>
            <p className="font-medium">Товары не найдены</p>
            <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
          </div>
          <Button type="button" variant="outline" onClick={() => changeFilters(EMPTY_STORE_PRODUCT_FILTERS)}>
            Сбросить фильтры
          </Button>
        </div>
      ) : (
        <ProductsResults
          visible={visible}
          shown={shown}
          selected={selected}
          allSelected={allShownSelected}
          quantities={quantities}
          onToggle={toggle}
          onToggleAll={toggleAllShown}
          onQuantity={(key, quantity) => setQuantities((current) => ({ ...current, [key]: quantity }))}
          onAdd={addRow}
          onOpen={setSelectedRow}
          onShowMore={() => setLimit((value) => value + 100)}
        />
      )}

      <CatalogOverlays
        selectedRow={selectedRow}
        markup={markup}
        allRows={marked}
        rows={visible}
        selectedRows={selectedRows}
        overlapsOpen={overlapsOpen}
        exportOpen={exportOpen}
        onCloseProduct={() => setSelectedRow(null)}
        onOverlapsOpenChange={setOverlapsOpen}
        onExportOpenChange={setExportOpen}
        onOpenProduct={(row) => {
          setOverlapsOpen(false);
          setSelectedRow(row);
        }}
      />
      <CatalogOrder />
    </div>
  );
}
