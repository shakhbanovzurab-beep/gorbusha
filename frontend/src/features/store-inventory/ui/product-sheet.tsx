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
  const [name, setName] = useState(product?.name ?? "");
  const [sku, setSku] = useState(product?.sku ?? "");
  const [supplierName, setSupplierName] = useState(product?.supplierName ?? "");
  const [category, setCategory] = useState(product?.category ?? "");
  const [memory, setMemory] = useState(product?.memory ?? "");
  const [color, setColor] = useState(product?.color ?? "");
  const [country, setCountry] = useState(product?.country ?? "");
  const [purchasePrice, setPurchasePrice] = useState(String(product?.purchasePrice ?? ""));
  const [retailPrice, setRetailPrice] = useState(String(product?.retailPrice ?? ""));
  const [stockAdjustment, setStockAdjustment] = useState(String(product?.stockAdjustment ?? 0));
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (!product) return null;
  const manual = product.source === "manual";

  const save = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || !sku.trim()) return;
    setSaving(true);
    void onSave(product, {
      name: name.trim(),
      sku: sku.trim(),
      supplierName: supplierName.trim(),
      category: category.trim(),
      memory: memory.trim(),
      color: color.trim(),
      country: country.trim(),
      purchasePrice: numberOrNull(purchasePrice),
      retailPrice: numberOrNull(retailPrice),
      stockAdjustment: Math.trunc(Number(stockAdjustment) || 0),
    }).then((saved) => {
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
                name={name}
                sku={sku}
                supplierName={supplierName}
                category={category}
                memory={memory}
                color={color}
                country={country}
                purchasePrice={purchasePrice}
                onName={setName}
                onSku={setSku}
                onSupplierName={setSupplierName}
                onCategory={setCategory}
                onMemory={setMemory}
                onColor={setColor}
                onCountry={setCountry}
                onPurchasePrice={setPurchasePrice}
              />
            ) : (
              <div className="grid gap-1.5">
                <Label htmlFor="edit-category">Категория</Label>
                <Input
                  id="edit-category"
                  value={category}
                  maxLength={120}
                  onChange={(event) => setCategory(event.target.value)}
                  placeholder="Например, смартфоны"
                />
              </div>
            )}

            <PriceFields
              retailPrice={retailPrice}
              stockAdjustment={stockAdjustment}
              manual={manual}
              onRetailPrice={setRetailPrice}
              onStockAdjustment={setStockAdjustment}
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
