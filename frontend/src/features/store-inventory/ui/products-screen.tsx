"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useSearchParams } from "@/lib/navigation";

import { type ProductRowAction, productKey, type StockFilter, type StoreProduct } from "../domain/product";
import type { OriginFilter } from "../domain/supply";
import { resultsStatus } from "../model/results-status";
import { useProductActions } from "../model/use-product-actions";
import { useProductBulk } from "../model/use-product-bulk";
import { useProductList } from "../model/use-product-list";
import { CategoryManagerDialog } from "./category-manager-dialog";
import { OriginSelect } from "./origin-filter";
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
import { SupplySection } from "./supply-section";

/** «Мои товары»: закупленный ассортимент, ручные позиции, остатки и цены реализации. */
export function ProductsScreen() {
  const requested = useSearchParams().get("q") ?? "";
  const [query, setQuery] = useState(requested);
  const [stock, setStock] = useState<StockFilter>("all");
  const [category, setCategory] = useState("");
  const [origin, setOrigin] = useState<OriginFilter>("all");
  const [selected, setSelected] = useState<StoreProduct | null>(null);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [managingCategories, setManagingCategories] = useState(false);
  const [productAction, setProductAction] = useState<{ kind: ProductRowAction; product: StoreProduct } | null>(null);

  const {
    supply,
    products,
    items,
    totals,
    totalCount,
    categories: categoryItems,
    refresh: refreshInventory,
  } = useProductList({ query, stock, category, origin });
  const categoryNames = categoryItems.map((item) => item.name);
  const bulk = useProductBulk({ items, refresh: refreshInventory });

  const actions = useProductActions({
    refresh: refreshInventory,
    onDone: () => setSelected(null),
  });

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6">
      <h1 className="sr-only">Мои товары</h1>

      <ProductsStats totals={totals} />
      {supply ? <SupplySection overview={supply} /> : null}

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
        >
          {supply ? <OriginSelect value={origin} onChange={setOrigin} /> : null}
        </ProductsToolbar>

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
      <PriceImportDialog open={importing} onOpenChange={setImporting} onImported={refreshInventory} />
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
        onChanged={refreshInventory}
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
          onApplied={refreshInventory}
        />
      ) : null}
    </div>
  );
}
