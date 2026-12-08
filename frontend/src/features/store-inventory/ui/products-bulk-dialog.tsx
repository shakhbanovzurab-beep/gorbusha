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

import type { BulkEditInput } from "../model/products";

type PriceMode = "keep" | "markup" | "retail";

const PRICE_MODES: { value: PriceMode; label: string }[] = [
  { value: "keep", label: "Не менять" },
  { value: "markup", label: "Наценка, %" },
  { value: "retail", label: "Цена реализации, ₽" },
];

/** Bulk prices, stock and category for the selected products. */
export function ProductsBulkDialog({
  open,
  count,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  count: number;
  onOpenChange: (open: boolean) => void;
  onApply: (input: BulkEditInput) => Promise<boolean>;
}) {
  const [mode, setMode] = useState<PriceMode>("keep");
  const [price, setPrice] = useState("");
  const [stock, setStock] = useState("");
  const [category, setCategory] = useState("");
  const [pending, setPending] = useState(false);

  const apply = () => {
    const hasPrice = mode !== "keep" && price.trim() !== "";
    const delta = stock.trim() === "" ? null : Math.trunc(Number(stock));
    const hasCategory = category.trim() !== "";
    if (mode !== "keep" && !hasPrice) {
      toast.error("Укажите значение цены");
      return;
    }
    if (!hasPrice && delta === null && !hasCategory) {
      toast.error("Заполните хотя бы одно поле");
      return;
    }
    setPending(true);
    void onApply({
      retailPriceSet: mode === "retail",
      retailPrice: mode === "retail" ? Number(price) : null,
      markupPercent: mode === "markup" ? Number(price) : null,
      stockDelta: delta,
      category: hasCategory ? category.trim() : null,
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
          <DialogDescription>
            Выбрано товаров: {count}. Заполните только те поля, которые нужно изменить.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-3">
          <div className="grid gap-1.5">
            <Label htmlFor="bulk-price-mode">Цена реализации</Label>
            <Select value={mode} onValueChange={(value) => setMode(value as PriceMode)}>
              <SelectTrigger id="bulk-price-mode">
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
            <Label htmlFor="bulk-stock">Изменить остаток на</Label>
            <Input
              id="bulk-stock"
              type="number"
              step="1"
              value={stock}
              onChange={(event) => setStock(event.target.value)}
              placeholder="Например, 10 или -2"
            />
            <p className="text-muted-foreground text-xs">Можно указать отрицательное число.</p>
          </div>

          <div className="grid gap-1.5">
            <Label htmlFor="bulk-category">Категория</Label>
            <Input
              id="bulk-category"
              value={category}
              maxLength={120}
              onChange={(event) => setCategory(event.target.value)}
              placeholder="Не менять"
            />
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
