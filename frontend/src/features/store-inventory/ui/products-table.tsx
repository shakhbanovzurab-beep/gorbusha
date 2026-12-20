import { ChevronRight, FolderInput, Package, Percent } from "lucide-react";

import { RowContextMenu } from "@/components/row-context-menu";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { integer, money } from "@/features/store-portal/domain/format";
import { useIsMobile } from "@/hooks/use-mobile";
import { selectionState } from "@/hooks/use-row-selection";

import { PRODUCT_SOURCE_LABELS, type ProductRowAction, productKey, type StoreProduct } from "../domain/product";
import { ProductsCards } from "./products-cards";

const stockClass = (stock: number) => {
  if (stock < 0) return "font-medium text-destructive tabular-nums";
  if (stock === 0) return "text-muted-foreground tabular-nums";
  return "font-medium text-emerald-700 tabular-nums dark:text-emerald-400";
};

/** Список «Моих товаров»: закупки и ручные позиции с остатком и ценами. */
export function ProductsTable({
  products,
  selected,
  categories,
  onOpen,
  onDelete,
  onAction,
  onToggle,
  onToggleAll,
}: {
  products: StoreProduct[];
  selected: Set<string>;
  categories: string[];
  onOpen: (product: StoreProduct) => void;
  onDelete: (product: StoreProduct) => void;
  onAction: (action: ProductRowAction, product: StoreProduct) => void;
  onToggle: (product: StoreProduct, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
}) {
  const mobile = useIsMobile();
  const allSelected = products.length > 0 && products.every((product) => selected.has(productKey(product)));
  const someSelected = products.some((product) => selected.has(productKey(product)));
  if (mobile) {
    return (
      <ProductsCards
        products={products}
        selected={selected}
        categories={categories}
        onOpen={onOpen}
        onDelete={onDelete}
        onAction={onAction}
        onToggle={onToggle}
        onToggleAll={onToggleAll}
      />
    );
  }
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table className="min-w-[940px]">
        <TableHeader>
          <TableRow>
            <TableHead className="w-10 px-3">
              <Checkbox
                checked={selectionState(allSelected, someSelected)}
                onCheckedChange={(value) => onToggleAll(value === true)}
                aria-label="Выбрать все товары"
              />
            </TableHead>
            <TableHead className="px-4">Товар</TableHead>
            <TableHead className="px-3">Источник</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Цена реализации</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="px-3 text-end">Продано</TableHead>
            <TableHead className="w-10 px-3" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {products.map((product) => (
            <RowContextMenu
              key={productKey(product)}
              onOpen={() => onOpen(product)}
              onDelete={() => onDelete(product)}
              deleteLabel="Удалить"
              actions={
                <>
                  <ContextMenuSeparator />
                  <ContextMenuItem
                    disabled={product.category === "" && categories.length === 0}
                    onSelect={() => onAction("move", product)}
                  >
                    <FolderInput />
                    Переместить
                  </ContextMenuItem>
                  <ContextMenuItem
                    disabled={product.purchasePrice === null}
                    onSelect={() => onAction("markup", product)}
                  >
                    <Percent />
                    Установить наценку
                  </ContextMenuItem>
                  <ContextMenuItem onSelect={() => onAction("stock", product)}>
                    <Package />
                    Изменить остаток
                  </ContextMenuItem>
                </>
              }
            >
              <TableRow
                data-selected={selected.has(productKey(product))}
                tabIndex={0}
                onClick={() => onOpen(product)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onOpen(product);
                  }
                }}
                className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none data-[selected=true]:bg-muted/30"
              >
                <TableCell className="px-3 py-2.5" onClick={(event) => event.stopPropagation()}>
                  <Checkbox
                    checked={selected.has(productKey(product))}
                    onCheckedChange={(value) => onToggle(product, value === true)}
                    aria-label={`Выбрать ${product.name}`}
                  />
                </TableCell>
                <TableCell className="px-4 py-2.5">
                  <p className="font-medium">{product.name}</p>
                  <p className="text-muted-foreground text-xs">{product.sku || "без артикула"}</p>
                  {product.memory || product.color || product.country ? (
                    <p className="text-muted-foreground text-xs">
                      {[product.memory, product.color, product.country].filter(Boolean).join(" · ")}
                    </p>
                  ) : null}
                </TableCell>
                <TableCell className="px-3 py-2.5">
                  <Badge variant="outline">{PRODUCT_SOURCE_LABELS[product.source]}</Badge>
                  {product.supplierName ? (
                    <p className="mt-1 max-w-40 truncate text-muted-foreground text-xs">{product.supplierName}</p>
                  ) : null}
                </TableCell>
                <TableCell className="px-3 py-2.5 text-end tabular-nums">
                  {product.purchasePrice === null ? "—" : money(product.purchasePrice)}
                </TableCell>
                <TableCell className="px-3 py-2.5 text-end tabular-nums">
                  {product.retailPrice === null ? "—" : money(product.retailPrice)}
                </TableCell>
                <TableCell className={`px-3 py-2.5 text-end ${stockClass(product.stock)}`}>
                  {integer(product.stock)}
                </TableCell>
                <TableCell className="px-3 py-2.5 text-end text-muted-foreground tabular-nums">
                  {integer(product.sold)}
                </TableCell>
                <TableCell className="px-3 py-2.5">
                  <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
                </TableCell>
              </TableRow>
            </RowContextMenu>
          ))}
        </TableBody>
      </Table>
      <span className="sr-only">Всего {products.length} позиций</span>
    </div>
  );
}
