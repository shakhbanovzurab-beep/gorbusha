"use client";

import { useEffect, useState } from "react";

import { Trash2 } from "lucide-react";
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
import type { StoreProduct } from "@/features/store-inventory/domain/product";
import { loadProducts } from "@/features/store-inventory/model/products";
import { integer, money } from "@/features/store-portal/domain/format";

import { emptyManualSaleLine, type ManualSaleLineDraft } from "../domain/manual-sale";
import { recordManualSale } from "../model/sales";
import { ManualSaleLineEditor } from "./manual-sale-line-editor";

const localNow = () => {
  const date = new Date();
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
};

/** Records an offline sale by hand: products come from «Мои товары», the rest is editable. */
export function ManualSaleDialog({
  open,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [products, setProducts] = useState<StoreProduct[]>([]);
  const [customer, setCustomer] = useState("");
  const [occurredAt, setOccurredAt] = useState(localNow);
  const [line, setLine] = useState<ManualSaleLineDraft>(emptyManualSaleLine);
  const [lines, setLines] = useState<ManualSaleLineDraft[]>([]);
  const [pending, setPending] = useState(false);
  const total = lines.reduce((sum, item) => sum + item.price * item.quantity, 0);
  const cost = lines.reduce((sum, item) => sum + item.cost * item.quantity, 0);

  useEffect(() => {
    if (!open) return;
    void loadProducts({ query: "", stock: "all" })
      .then((page) => setProducts(page.items))
      .catch(() => setProducts([]));
  }, [open]);

  const pick = (key: string) => {
    const product = products.find((item) => (item.productId ?? item.id ?? item.sku) === key);
    if (!product) return;
    setLine({
      id: crypto.randomUUID(),
      sku: product.sku,
      name: product.name,
      quantity: 1,
      price: product.retailPrice ?? product.purchasePrice ?? 0,
      cost: product.purchasePrice ?? 0,
    });
  };

  const add = () => {
    const name = line.name.trim();
    if (!name || line.quantity < 1) {
      toast.error("Укажите товар и количество");
      return;
    }
    setLines((current) => [...current, { ...line, name, sku: line.sku.trim() }]);
    setLine(emptyManualSaleLine());
  };

  const save = async () => {
    if (lines.length === 0) {
      toast.error("Добавьте хотя бы один товар");
      return;
    }
    setPending(true);
    await recordManualSale({
      customer: customer.trim(),
      occurredAt: occurredAt ? new Date(occurredAt).toISOString() : null,
      items: lines.map(({ sku, name, quantity, price, cost }) => ({ sku, name, quantity, price, cost })),
    })
      .then(() => {
        toast.success("Продажа добавлена");
        setCustomer("");
        setLines([]);
        setLine(emptyManualSaleLine());
        setOccurredAt(localNow());
        onOpenChange(false);
        onSaved();
      })
      .catch((error: unknown) => {
        toast.error("Не удалось добавить продажу", { description: String(error) });
      })
      .finally(() => setPending(false));
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Добавить продажу</DialogTitle>
          <DialogDescription>
            Офлайн-продажа попадёт в выручку, маржу и статистику каналов как ручная запись.
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="manual-sale-customer">Покупатель</Label>
            <Input
              id="manual-sale-customer"
              value={customer}
              onChange={(event) => setCustomer(event.target.value)}
              placeholder="Необязательно"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="manual-sale-date">Дата и время</Label>
            <Input
              id="manual-sale-date"
              type="datetime-local"
              value={occurredAt}
              onChange={(event) => setOccurredAt(event.target.value)}
            />
          </div>
        </div>

        <ManualSaleLineEditor products={products} line={line} onChange={setLine} onPick={pick} onAdd={add} />

        {lines.length > 0 ? (
          <ul className="flex flex-col divide-y rounded-lg border">
            {lines.map((item, index) => (
              <li key={item.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="min-w-0 flex-1 truncate">
                  {item.name} · {integer(item.quantity)} × {money(item.price)}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Убрать позицию"
                  onClick={() => setLines((current) => current.filter((_, position) => position !== index))}
                >
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        ) : null}

        <DialogFooter className="sm:justify-between">
          <p className="text-muted-foreground text-sm max-sm:order-last">
            {lines.length > 0 ? `Итого ${money(total)} · закупка ${money(cost)}` : "Добавьте позиции продажи"}
          </p>
          <div className="flex gap-2 *:flex-1 sm:*:flex-none">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="button" disabled={pending || lines.length === 0} onClick={() => void save()}>
              {pending ? "Сохраняем…" : "Сохранить"}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
