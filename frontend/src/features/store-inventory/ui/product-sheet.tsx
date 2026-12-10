"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";

import { PRODUCT_SOURCE_LABELS, type StoreProduct } from "../domain/product";
import type { ProductEditInput } from "../model/products";
import { ManualFields } from "./manual-fields";
import { PriceFields } from "./price-fields";
import { ProductSummary } from "./product-summary";

const numberOrNull = (value: string) => (value.trim() === "" ? null : Number(value));

type Draft = Record<
  | "name"
  | "sku"
  | "supplierName"
  | "category"
  | "memory"
  | "color"
  | "country"
  | "purchasePrice"
  | "retailPrice"
  | "stockAdjustment",
  string
>;

// Черновик формы из карточки: пустые поля становятся пустыми строками, остаток — нулём.
function draftOf(product: StoreProduct | null): Draft {
  return {
    name: product?.name ?? "",
    sku: product?.sku ?? "",
    supplierName: product?.supplierName ?? "",
    category: product?.category ?? "",
    memory: product?.memory ?? "",
    color: product?.color ?? "",
    country: product?.country ?? "",
    purchasePrice: String(product?.purchasePrice ?? ""),
    retailPrice: String(product?.retailPrice ?? ""),
    stockAdjustment: String(product?.stockAdjustment ?? 0),
  };
}

function inputOf(draft: Draft): ProductEditInput {
  return {
    name: draft.name.trim(),
    sku: draft.sku.trim(),
    supplierName: draft.supplierName.trim(),
    category: draft.category.trim(),
    memory: draft.memory.trim(),
    color: draft.color.trim(),
    country: draft.country.trim(),
    purchasePrice: numberOrNull(draft.purchasePrice),
    retailPrice: numberOrNull(draft.retailPrice),
    stockAdjustment: Math.trunc(Number(draft.stockAdjustment) || 0),
  };
}

/** Карточка товара: цены и остаток закупки или ручной позиции. */
export function ProductSheet({
  product,
  onOpenChange,
  onSave,
  onDelete,
}: {
  product: StoreProduct | null;
  onOpenChange: (open: boolean) => void;
  onSave: (product: StoreProduct, input: ProductEditInput) => Promise<boolean>;
  onDelete: (product: StoreProduct) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState(() => draftOf(product));
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const field = (key: keyof Draft) => (value: string) => setDraft((current) => ({ ...current, [key]: value }));

  if (!product) return null;
  const manual = product.source === "manual";

  const save = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!draft.name.trim() || !draft.sku.trim()) return;
    setSaving(true);
    void onSave(product, inputOf(draft)).then((saved) => {
      setSaving(false);
      if (saved) onOpenChange(false);
    });
  };

  const remove = () => {
    setDeleting(true);
    void onDelete(product).then((deleted) => {
      setDeleting(false);
      if (deleted) onOpenChange(false);
    });
  };

  return (
    <Sheet open={product !== null} onOpenChange={onOpenChange}>
      <SheetContent>
        <form onSubmit={save} className="flex h-full flex-col">
          <SheetHeader>
            <SheetTitle>{product.name}</SheetTitle>
            <SheetDescription>
              {PRODUCT_SOURCE_LABELS[product.source]}
              {product.supplierName ? ` · ${product.supplierName}` : ""}
            </SheetDescription>
          </SheetHeader>

          <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4">
            <ProductSummary product={product} />

            {manual ? (
              <ManualFields
                name={draft.name}
                sku={draft.sku}
                supplierName={draft.supplierName}
                category={draft.category}
                memory={draft.memory}
                color={draft.color}
                country={draft.country}
                purchasePrice={draft.purchasePrice}
                onName={field("name")}
                onSku={field("sku")}
                onSupplierName={field("supplierName")}
                onCategory={field("category")}
                onMemory={field("memory")}
                onColor={field("color")}
                onCountry={field("country")}
                onPurchasePrice={field("purchasePrice")}
              />
            ) : (
              <div className="grid gap-1.5">
                <Label htmlFor="edit-category">Категория</Label>
                <Input
                  id="edit-category"
                  value={draft.category}
                  maxLength={120}
                  onChange={(event) => field("category")(event.target.value)}
                  placeholder="Например, смартфоны"
                />
              </div>
            )}

            <PriceFields
              retailPrice={draft.retailPrice}
              stockAdjustment={draft.stockAdjustment}
              manual={manual}
              onRetailPrice={field("retailPrice")}
              onStockAdjustment={field("stockAdjustment")}
            />
          </div>

          <SheetFooter className="flex-row justify-between gap-2 border-t">
            <Button
              type="button"
              variant="ghost"
              className="text-destructive hover:text-destructive"
              onClick={remove}
              disabled={deleting || (!manual && !product.id)}
            >
              {manual ? "Удалить" : "Сбросить настройки"}
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Сохраняем…" : "Сохранить"}
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
