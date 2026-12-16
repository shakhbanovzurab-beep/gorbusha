"use client";

import { useState } from "react";

import { Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import type { ProductCategory } from "../model/categories";
import type { ManualProductInput } from "../model/products";
import { CategorySelect } from "./category-select";

/** Добавление товара, которого нет в закупках. */
export function ProductForm({
  open,
  categories,
  onOpenChange,
  onSubmit,
  onImport,
}: {
  open: boolean;
  categories: ProductCategory[];
  onOpenChange: (open: boolean) => void;
  onSubmit: (input: ManualProductInput) => Promise<boolean>;
  onImport: () => void;
}) {
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [supplierName, setSupplierName] = useState("");
  const [memory, setMemory] = useState("");
  const [color, setColor] = useState("");
  const [country, setCountry] = useState("");
  const [category, setCategory] = useState("");
  const [purchasePrice, setPurchasePrice] = useState("");
  const [retailPrice, setRetailPrice] = useState("");
  const [stock, setStock] = useState("0");
  const [saving, setSaving] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || !sku.trim()) return;
    setSaving(true);
    void onSubmit({
      name: name.trim(),
      sku: sku.trim(),
      supplierName: supplierName.trim(),
      category,
      memory: memory.trim(),
      color: color.trim(),
      country: country.trim(),
      purchasePrice: purchasePrice === "" ? null : Number(purchasePrice),
      retailPrice: retailPrice === "" ? null : Number(retailPrice),
      stock: Math.max(0, Math.trunc(Number(stock) || 0)),
    }).then((saved) => {
      setSaving(false);
      if (saved) onOpenChange(false);
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Добавить товар</DialogTitle>
            <DialogDescription>Товар, который магазин продаёт вне закупок на платформе.</DialogDescription>
          </DialogHeader>

          <div className="grid gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="manual-name">Название</Label>
              <Input id="manual-name" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="grid gap-1.5">
                <Label htmlFor="manual-sku">Артикул</Label>
                <Input id="manual-sku" value={sku} onChange={(e) => setSku(e.target.value)} required />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="manual-supplier">Поставщик</Label>
                <Input
                  id="manual-supplier"
                  value={supplierName}
                  onChange={(e) => setSupplierName(e.target.value)}
                  placeholder="Необязательно"
                />
              </div>
            </div>
            <CategorySelect id="manual-category" value={category} categories={categories} onChange={setCategory} />
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="grid gap-1.5">
                <Label htmlFor="manual-memory">Память</Label>
                <Input
                  id="manual-memory"
                  value={memory}
                  maxLength={40}
                  onChange={(event) => setMemory(event.target.value)}
                  placeholder="128 ГБ"
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="manual-color">Цвет</Label>
                <Input
                  id="manual-color"
                  value={color}
                  maxLength={80}
                  onChange={(event) => setColor(event.target.value)}
                  placeholder="Чёрный"
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="manual-country">Страна</Label>
                <Input
                  id="manual-country"
                  value={country}
                  maxLength={80}
                  onChange={(event) => setCountry(event.target.value)}
                  placeholder="Китай"
                />
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="grid gap-1.5">
                <Label htmlFor="manual-purchase">Закупка, ₽</Label>
                <Input
                  id="manual-purchase"
                  type="number"
                  min="0"
                  step="0.01"
                  value={purchasePrice}
                  onChange={(e) => setPurchasePrice(e.target.value)}
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="manual-retail">Цена реализации, ₽</Label>
                <Input
                  id="manual-retail"
                  type="number"
                  min="0"
                  step="0.01"
                  value={retailPrice}
                  onChange={(e) => setRetailPrice(e.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="manual-stock">Остаток</Label>
              <Input
                id="manual-stock"
                type="number"
                min="0"
                step="1"
                value={stock}
                onChange={(e) => setStock(e.target.value)}
              />
            </div>
          </div>

          <DialogFooter className="sm:justify-between">
            <Button type="button" variant="outline" onClick={onImport}>
              <Upload />
              Импорт прайс-листа
            </Button>
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                Отмена
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? "Сохраняем…" : "Добавить"}
              </Button>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
