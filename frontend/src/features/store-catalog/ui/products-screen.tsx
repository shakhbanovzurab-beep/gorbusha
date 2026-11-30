"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { PackageSearch } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useStoreOrdersStore } from "@/features/store-orders/model/store";
import { OrderDraftSheet } from "@/features/store-orders/ui/order-draft-sheet";
import { integer } from "@/features/store-portal/domain/format";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useSearchParams } from "@/lib/navigation";

import { listMarket } from "../model/market-api";
import {
  availableForOrder,
  EMPTY_STORE_PRODUCT_FILTERS,
  type StoreProductFilters,
  type StoreProductRow,
  type StoreProductSort,
  supplierOptions,
  visibleStoreRows,
} from "../model/products";
import { rowToOrderItem } from "./product-order";
import { ProductSheet } from "./product-sheet";
import { ProductsBulkBar } from "./products-bulk-bar";
import { ProductsOrderBar } from "./products-order-bar";
import { ProductsResults } from "./products-results";
import { ProductsStats } from "./products-stats";
import { ProductsToolbar } from "./products-toolbar";

/** The market: every supplier's goods with quick quantity, bulk add and a live draft order strip. */
export function ProductsScreen() {
  const [rows, setRows] = useState<StoreProductRow[]>([]);
  const orders = useStoreOrdersStore((state) => state.orders);
  const activeDraftId = useStoreOrdersStore((state) => state.activeDraftId);
  const addItems = useStoreOrdersStore((state) => state.addItems);
  const loadOrders = useStoreOrdersStore((state) => state.load);
  const selectDraft = useStoreOrdersStore((state) => state.selectDraft);
  const params = useSearchParams();
  const initialSupplier = params.get("supplier");
  const initialQuery = params.get("q") ?? "";

  const refresh = useCallback(() => {
    void listMarket()
      .then(setRows)
      .catch(() => undefined);
    void loadOrders().catch(() => undefined);
  }, [loadOrders]);

  useEffect(() => {
    refresh();
  }, [refresh]);
  useRefreshOnFocus(refresh);
  const suppliers = useMemo(() => supplierOptions(rows), [rows]);
  const [filters, setFilters] = useState<StoreProductFilters>({
    ...EMPTY_STORE_PRODUCT_FILTERS,
    query: initialQuery,
    suppliers: initialSupplier ? [initialSupplier] : [],
  });
  const [sort, setSort] = useState<StoreProductSort>("name");
  const [selectedRow, setSelectedRow] = useState<StoreProductRow | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [bulkQuantity, setBulkQuantity] = useState(1);
  const [limit, setLimit] = useState(80);
  const [draftOpen, setDraftOpen] = useState(false);

  const visible = useMemo(() => visibleStoreRows(rows, filters, sort), [rows, filters, sort]);
  const shown = useMemo(() => visible.slice(0, limit), [visible, limit]);
  const activeDraft = useMemo(
    () =>
      orders.find((order) => order.id === activeDraftId && order.status === "draft") ??
      orders.find((order) => order.status === "draft") ??
      null,
    [orders, activeDraftId],
  );

  const changeFilters = (next: StoreProductFilters) => {
    setFilters(next);
    setSelected(new Set());
    setLimit(80);
  };
  const setQuantity = (key: string, quantity: number) => setQuantities((current) => ({ ...current, [key]: quantity }));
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
      for (const row of shown) {
        if (!availableForOrder(row)) continue;
        if (checked) next.add(row.product.key);
        else next.delete(row.product.key);
      }
      return next;
    });
  const orderableShown = shown.filter(availableForOrder);
  const allShownSelected = orderableShown.length > 0 && orderableShown.every((row) => selected.has(row.product.key));

  const addRow = (row: StoreProductRow, quantity: number) => {
    void addItems([rowToOrderItem(row, quantity)])
      .then(() => toast.success(`Добавлено ${integer(quantity)} шт. · ${row.best.supplierName}`))
      .catch((error: unknown) => toast.error("Не удалось добавить в заказ", { description: String(error) }));
  };
  const addSelected = () => {
    const chosen = visible.filter((row) => selected.has(row.product.key) && availableForOrder(row));
    if (chosen.length === 0) {
      toast.error("Выбранные товары закончились");
      return;
    }
    void addItems(chosen.map((row) => rowToOrderItem(row, bulkQuantity)))
      .then(() => {
        toast.success(`Добавлено позиций: ${integer(chosen.length)}`);
        setSelected(new Set());
      })
      .catch((error: unknown) => toast.error("Не удалось добавить в заказ", { description: String(error) }));
  };

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-28">
      <h1 className="sr-only">Каталог</h1>

      <ProductsStats rows={rows} />

      <div className="flex flex-col gap-3">
        <ProductsToolbar
          filters={filters}
          onChange={changeFilters}
          sort={sort}
          onSortChange={setSort}
          suppliers={suppliers}
          found={visible.length}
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
            onQuantity={setQuantity}
            onAdd={addRow}
            onOpen={setSelectedRow}
            onSelectAll={() => setSelected(new Set(visible.map((row) => row.product.key)))}
            onClearSelection={() => setSelected(new Set())}
            onShowMore={() => setLimit((value) => value + 80)}
          />
        )}
      </div>

      <ProductSheet row={selectedRow} onClose={() => setSelectedRow(null)} />
      <ProductsOrderBar
        order={activeDraft}
        onOpen={() => {
          if (!activeDraft) return;
          selectDraft(activeDraft.id);
          setDraftOpen(true);
        }}
      />
      <OrderDraftSheet
        key={activeDraft?.id ?? "none"}
        order={draftOpen ? activeDraft : null}
        onOpenChange={(open) => {
          setDraftOpen(open);
          if (!open) setSelectedRow(null);
        }}
      />
    </div>
  );
}
