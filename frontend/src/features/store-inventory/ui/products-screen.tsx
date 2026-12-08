"use client";

import { useEffect, useState } from "react";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Package } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useSearchParams } from "@/lib/navigation";

import type { StockFilter, StoreProduct } from "../domain/product";
import { loadCategories, loadProducts } from "../model/products";
import { useProductActions } from "../model/use-product-actions";
import { useProductBulk } from "../model/use-product-bulk";
import { CategoryDialog } from "./category-dialog";
import { PriceImportDialog } from "./price-import-dialog";
import { ProductForm } from "./product-form";
import { ProductSheet } from "./product-sheet";
import { ProductsBulkBar } from "./products-bulk-bar";
import { ProductsBulkDialog } from "./products-bulk-dialog";
import { ProductsStats } from "./products-stats";
import { ProductsTable } from "./products-table";
import { ProductsToolbar } from "./products-toolbar";

const EMPTY_TOTALS = { count: 0, units: 0, purchaseValue: 0, retailValue: 0 };

/** «Мои товары»: закупленный ассортимент, ручные позиции, остатки и цены реализации. */
export function ProductsScreen() {
  const requested = useSearchParams().get("q") ?? "";
  const [query, setQuery] = useState(requested);
  const [appliedQuery, setAppliedQuery] = useState(requested);
  const [stock, setStock] = useState<StockFilter>("all");
  const [category, setCategory] = useState("");
  const [selected, setSelected] = useState<StoreProduct | null>(null);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [creatingCategory, setCreatingCategory] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setAppliedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  const categories = useQuery({ queryKey: ["store-categories"], queryFn: loadCategories });
  const products = useInfiniteQuery({
    queryKey: ["store-inventory", appliedQuery, stock, category],
    queryFn: ({ pageParam }) => loadProducts({ query: appliedQuery, stock, category, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
  useRefreshOnFocus(() => void products.refetch());

  const items = products.data?.pages.flatMap((page) => page.items) ?? [];
  const totals = products.data?.pages[0]?.totals ?? EMPTY_TOTALS;
  const totalCount = products.data?.pages[0]?.totalCount ?? 0;
  const bulk = useProductBulk({ items, refresh: () => void products.refetch() });

  const actions = useProductActions({
    refresh: () => void products.refetch(),
    onDone: () => setSelected(null),
  });

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-32">
      <h1 className="sr-only">Мои товары</h1>

      <ProductsStats totals={totals} />

      <div className="flex flex-col gap-3">
        <ProductsToolbar
          query={query}
          onQueryChange={setQuery}
          stock={stock}
          onStockChange={setStock}
          category={category}
          categories={(categories.data ?? []).map((item) => item.name)}
          onCategoryChange={setCategory}
          onCreateCategory={() => setCreatingCategory(true)}
          total={totalCount}
          onAdd={() => setAdding(true)}
        />

        {bulk.count > 0 ? (
          <ProductsBulkBar
            count={bulk.count}
            pending={bulk.pending}
            onEdit={() => bulk.setEditing(true)}
            onDelete={() => void bulk.remove()}
            onClear={bulk.clear}
          />
        ) : null}

        {products.isPending ? (
          <div className="rounded-xl border bg-card px-6 py-16 text-center text-muted-foreground text-sm">
            Загружаем товары…
          </div>
        ) : products.isError ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <p className="font-medium">Не удалось загрузить товары</p>
            <Button type="button" variant="outline" onClick={() => void products.refetch()}>
              Повторить
            </Button>
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
            <Package className="size-8 text-muted-foreground" aria-hidden="true" />
            <div>
              <p className="font-medium">Товаров не найдено</p>
              <p className="text-muted-foreground text-sm">
                Закупите товары у поставщиков или добавьте позицию вручную.
              </p>
            </div>
            <Button type="button" variant="outline" onClick={() => setAdding(true)}>
              Добавить товар
            </Button>
          </div>
        ) : (
          <ProductsTable
            products={items}
            selected={bulk.selectedKeys}
            onOpen={setSelected}
            onToggle={bulk.toggle}
            onToggleAll={(checked) => bulk.toggleAll(checked)}
          />
        )}

        {products.hasNextPage ? (
          <div className="flex justify-center">
            <Button
              type="button"
              variant="outline"
              onClick={() => void products.fetchNextPage()}
              disabled={products.isFetchingNextPage}
            >
              Показать ещё
            </Button>
          </div>
        ) : null}
      </div>

      <ProductForm
        key={adding ? "open" : "closed"}
        open={adding}
        onOpenChange={setAdding}
        onSubmit={actions.create}
        onImport={() => {
          setAdding(false);
          setImporting(true);
        }}
      />
      <PriceImportDialog open={importing} onOpenChange={setImporting} onImported={() => void products.refetch()} />
      <ProductsBulkDialog
        key={bulk.editing ? "open" : "closed"}
        open={bulk.editing}
        count={bulk.count}
        categories={(categories.data ?? []).map((item) => item.name)}
        onOpenChange={bulk.setEditing}
        onApply={bulk.apply}
      />
      <CategoryDialog
        key={creatingCategory ? "open" : "closed"}
        open={creatingCategory}
        onOpenChange={setCreatingCategory}
        onCreated={() => void categories.refetch()}
      />
      <ProductSheet
        key={selected ? (selected.productId ?? selected.id ?? selected.sku) : "none"}
        product={selected}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        onSave={actions.save}
        onDelete={actions.remove}
      />
    </div>
  );
}
