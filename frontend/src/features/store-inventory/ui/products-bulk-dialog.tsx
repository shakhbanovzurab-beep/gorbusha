"use client";

import { useState } from "react";

import { toast } from "sonner";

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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { categoryOptions } from "../domain/category-tree";
import type { BulkEditInput } from "../model/bulk-products";
import type { ProductCategory } from "../model/categories";

type PriceMode = "keep" | "markup" | "retail";

const PRICE_MODES: { value: PriceMode; label: string }[] = [
  { value: "keep", label: "Не менять" },
  { value: "markup", label: "Наценка, %" },
  { value: "retail", label: "Цена реализации, ₽" },
];

/** Bulk prices, stock and category for the selected products. */
export function ProductsBulkDialog({
  open,
  categories,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  categories: ProductCategory[];
  onOpenChange: (open: boolean) => void;
  onApply: (input: BulkEditInput) => Promise<boolean>;
}) {
  const [mode, setMode] = useState<PriceMode>("keep");
  const [price, setPrice] = useState("");
  const [stock, setStock] = useState("");
  const [category, setCategory] = useState("__keep__");
  const [pending, setPending] = useState(false);
  const options = categoryOptions(categories);

  const apply = () => {
    const hasPrice = mode !== "keep" && price.trim() !== "";
    const newStock = stock.trim() === "" ? null : Math.trunc(Number(stock));
    let nextCategory: string | null = null;
    if (category === "__none__") nextCategory = "";
    else if (category !== "__keep__") nextCategory = category;
    if (mode !== "keep" && !hasPrice) {
      toast.error("Укажите значение цены");
      return;
    }
    if (!hasPrice && newStock === null && nextCategory === null) {
      toast.error("Заполните хотя бы одно поле");
      return;
    }
    setPending(true);
    void onApply({
      retailPriceSet: mode === "retail",
      retailPrice: mode === "retail" ? Number(price) : null,
      markupPercent: mode === "markup" ? Number(price) : null,
      stock: newStock,
      category: nextCategory,
    }).then((saved) => {
      setPending(false);
      if (saved) onOpenChange(false);
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Изменить выбранные товары</DialogTitle>
          <DialogDescription>Заполните только те поля, которые нужно изменить.</DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-3">
          <div className="grid gap-1.5">
            <Label htmlFor="bulk-price-mode">Цена реализации</Label>
            <Select value={mode} onValueChange={(value) => setMode(value as PriceMode)}>
              <SelectTrigger id="bulk-price-mode" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PRICE_MODES.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {mode !== "keep" ? (
            <div className="grid gap-1.5">
              <Label htmlFor="bulk-price">{mode === "markup" ? "Наценка от закупки, %" : "Новая цена, ₽"}</Label>
              <Input
                id="bulk-price"
                type="number"
                min="0"
                step={mode === "markup" ? "1" : "0.01"}
                value={price}
                onChange={(event) => setPrice(event.target.value)}
              />
              {mode === "markup" ? (
                <p className="text-muted-foreground text-xs">Для каждого товара цена = закупка + указанная наценка.</p>
              ) : null}
            </div>
          ) : null}

          <div className="grid gap-1.5">
            <Label htmlFor="bulk-stock">Новый остаток</Label>
            <Input
              id="bulk-stock"
              type="number"
              min="0"
              step="1"
              value={stock}
              onChange={(event) => {
                const raw = event.target.value;
                const value = Math.trunc(Number(raw));
                setStock(raw === "" || !Number.isFinite(value) ? "" : String(Math.max(0, value)));
              }}
              placeholder="Не менять"
            />
          </div>

          <div className="grid gap-1.5">
            <Label htmlFor="bulk-category">Перенести в категорию</Label>
            <Select value={category} onValueChange={setCategory}>
              <SelectTrigger id="bulk-category" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__keep__">Не менять</SelectItem>
                <SelectItem value="__none__">Без категории</SelectItem>
                {options.map((item) => (
                  <SelectItem key={item.name} value={item.name}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending}>
            {pending ? "Применяем…" : "Применить"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
