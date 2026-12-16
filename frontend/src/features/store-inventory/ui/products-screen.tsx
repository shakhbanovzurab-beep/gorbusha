"use client";

import { useEffect, useState } from "react";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { useDomainRefresh } from "@/hooks/use-domain-refresh";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useSearchParams } from "@/lib/navigation";

import { type ProductRowAction, productKey, type StockFilter, type StoreProduct } from "../domain/product";
import { loadCategories } from "../model/categories";
import { loadProducts } from "../model/products";
import { resultsStatus } from "../model/results-status";
import { useProductActions } from "../model/use-product-actions";
import { useProductBulk } from "../model/use-product-bulk";
import { CategoryManagerDialog } from "./category-manager-dialog";
import { PriceImportDialog } from "./price-import-dialog";
import { ProductActionDialog } from "./product-action-dialog";
import { ProductForm } from "./product-form";
import { ProductSheet } from "./product-sheet";
import { ProductsBulkBar } from "./products-bulk-bar";
import { ProductsBulkDialog } from "./products-bulk-dialog";
import { ProductsResults } from "./products-results";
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
  const [managingCategories, setManagingCategories] = useState(false);
  const [productAction, setProductAction] = useState<{ kind: ProductRowAction; product: StoreProduct } | null>(null);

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
  const categoryItems = categories.data ?? [];
  const categoryNames = categoryItems.map((item) => item.name);
  const refreshCategories = () => {
    void categories.refetch();
    void products.refetch();
  };
  useDomainRefresh("inventory", refreshCategories);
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
          categories={categoryItems}
          onCategoryChange={setCategory}
          onManageCategories={() => setManagingCategories(true)}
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

        <ProductsResults
          status={resultsStatus(products, items.length)}
          onRetry={() => void products.refetch()}
          onAdd={() => setAdding(true)}
        >
          <ProductsTable
            products={items}
            selected={bulk.selectedKeys}
            categories={categoryNames}
            onOpen={setSelected}
            onAction={(kind, product) => setProductAction({ kind, product })}
            onDelete={(product) => {
              bulk.toggle(product, false);
              void actions.removeFromList(product);
            }}
            onToggle={bulk.toggle}
            onToggleAll={(checked) => bulk.toggleAll(checked)}
          />
        </ProductsResults>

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
        categories={categoryItems}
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
        categories={categoryItems}
        onOpenChange={bulk.setEditing}
        onApply={bulk.apply}
      />
      <CategoryManagerDialog
        open={managingCategories}
        onOpenChange={setManagingCategories}
        categories={categoryItems}
        onChanged={refreshCategories}
        onRenamed={(oldName, newName) => {
          if (category.toLocaleLowerCase() === oldName.toLocaleLowerCase()) setCategory(newName);
        }}
        onMoved={(name, destination) => {
          if (category.toLocaleLowerCase() === name.toLocaleLowerCase()) setCategory(destination);
        }}
        onDeleted={(names) => {
          if (names.some((name) => name.toLocaleLowerCase() === category.toLocaleLowerCase())) {
            setCategory("");
          }
        }}
      />
      <ProductSheet
        key={selected ? (selected.productId ?? selected.id ?? selected.sku) : "none"}
        product={selected}
        categories={categoryItems}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        onSave={actions.save}
        onDelete={actions.remove}
      />
      {productAction ? (
        <ProductActionDialog
          key={`${productAction.kind}-${productKey(productAction.product)}`}
          action={productAction}
          categories={categoryItems}
          onClose={() => setProductAction(null)}
          onApplied={refreshCategories}
        />
      ) : null}
    </div>
  );
}
