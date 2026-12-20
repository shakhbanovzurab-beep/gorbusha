"use client";

import { FolderInput, MoreVertical, Package, Pencil, Percent, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { integer, money } from "@/features/store-portal/domain/format";
import { selectionState } from "@/hooks/use-row-selection";

import { PRODUCT_SOURCE_LABELS, type ProductRowAction, productKey, type StoreProduct } from "../domain/product";

const stockClass = (stock: number) => {
  if (stock < 0) return "font-medium text-destructive tabular-nums";
  if (stock === 0) return "text-muted-foreground tabular-nums";
  return "font-medium text-emerald-700 tabular-nums dark:text-emerald-400";
};

type ProductsCardsProps = {
  products: StoreProduct[];
  selected: Set<string>;
  categories: string[];
  onOpen: (product: StoreProduct) => void;
  onDelete: (product: StoreProduct) => void;
  onAction: (action: ProductRowAction, product: StoreProduct) => void;
  onToggle: (product: StoreProduct, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
};

/** «Мои товары» карточками на телефоне и планшете. */
export function ProductsCards({
  products,
  selected,
  categories,
  onOpen,
  onDelete,
  onAction,
  onToggle,
  onToggleAll,
}: ProductsCardsProps) {
  const allSelected = products.length > 0 && products.every((product) => selected.has(productKey(product)));
  const someSelected = products.some((product) => selected.has(productKey(product)));

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-3 rounded-xl border bg-card px-3 py-2">
        <span className="flex items-center gap-2 text-sm">
          <Checkbox
            checked={selectionState(allSelected, someSelected)}
            onCheckedChange={(value) => onToggleAll(value === true)}
            aria-label="Выбрать все товары"
          />
          Выбрать все
        </span>
        <span className="text-muted-foreground text-xs tabular-nums">{products.length} позиций</span>
      </div>

      <ul className="flex flex-col gap-2">
        {products.map((product) => {
          const key = productKey(product);
          const canMove = !(product.category === "" && categories.length === 0);
          return (
            <li
              key={key}
              data-selected={selected.has(key)}
              className="rounded-xl border bg-card p-3 data-[selected=true]:bg-muted/30"
            >
              <div className="flex items-start gap-2.5">
                <Checkbox
                  checked={selected.has(key)}
                  onCheckedChange={(value) => onToggle(product, value === true)}
                  aria-label={`Выбрать ${product.name}`}
                  className="mt-1 shrink-0"
                />
                <button
                  type="button"
                  onClick={() => onOpen(product)}
                  className="min-w-0 flex-1 text-start focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                >
                  <span className="block font-medium">{product.name}</span>
                  <span className="mt-0.5 block text-muted-foreground text-xs">{product.sku || "без артикула"}</span>
                  {product.memory || product.color || product.country ? (
                    <span className="mt-0.5 block text-muted-foreground text-xs">
                      {[product.memory, product.color, product.country].filter(Boolean).join(" · ")}
                    </span>
                  ) : null}
                  <span className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Badge variant="outline">{PRODUCT_SOURCE_LABELS[product.source]}</Badge>
                    {product.supplierName ? (
                      <span className="truncate text-muted-foreground text-xs">{product.supplierName}</span>
                    ) : null}
                  </span>
                  <span className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 border-t pt-2 text-xs sm:grid-cols-4">
                    <span className="flex flex-col gap-0.5">
                      <span className="text-muted-foreground">Закупка</span>
                      <span className="tabular-nums">
                        {product.purchasePrice === null ? "—" : money(product.purchasePrice)}
                      </span>
                    </span>
                    <span className="flex flex-col gap-0.5">
                      <span className="text-muted-foreground">Цена реализации</span>
                      <span className="tabular-nums">
                        {product.retailPrice === null ? "—" : money(product.retailPrice)}
                      </span>
                    </span>
                    <span className="flex flex-col gap-0.5">
                      <span className="text-muted-foreground">Остаток</span>
                      <span className={stockClass(product.stock)}>{integer(product.stock)}</span>
                    </span>
                    <span className="flex flex-col gap-0.5">
                      <span className="text-muted-foreground">Продано</span>
                      <span className="text-muted-foreground tabular-nums">{integer(product.sold)}</span>
                    </span>
                  </span>
                </button>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      className="shrink-0"
                      aria-label={`Действия с товаром ${product.name}`}
                    >
                      <MoreVertical />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="w-52">
                    <DropdownMenuItem onSelect={() => onOpen(product)}>
                      <Pencil />
                      Открыть
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem disabled={!canMove} onSelect={() => onAction("move", product)}>
                      <FolderInput />
                      Переместить
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      disabled={product.purchasePrice === null}
                      onSelect={() => onAction("markup", product)}
                    >
                      <Percent />
                      Установить наценку
                    </DropdownMenuItem>
                    <DropdownMenuItem onSelect={() => onAction("stock", product)}>
                      <Package />
                      Изменить остаток
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem variant="destructive" onSelect={() => onDelete(product)}>
                      <Trash2 />
                      Удалить
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
