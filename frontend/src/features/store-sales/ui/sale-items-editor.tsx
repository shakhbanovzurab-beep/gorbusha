"use client";

import { useState } from "react";

import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { QuantityStepper } from "@/features/store-orders/ui/quantity-stepper";
import { money } from "@/features/store-portal/domain/format";

import type { StoreSale } from "../domain/sale";
import {
  addProduct,
  draftOf,
  linesChanged,
  linesTotal,
  MAX_LINE_QUANTITY,
  removeLine,
  type SaleLineDraft,
  setLineQuantity,
} from "../domain/sale-lines";
import { SaleProductPicker } from "./sale-product-picker";

/** Правка состава: количество, удаление и товары магазина; сохраняется целиком одной кнопкой. */
export function SaleItemsEditor({
  sale,
  onSave,
  onClose,
}: {
  sale: StoreSale;
  onSave: (lines: SaleLineDraft[]) => Promise<boolean>;
  onClose: () => void;
}) {
  const [lines, setLines] = useState(() => draftOf(sale.items));
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    const saved = await onSave(lines).finally(() => setSaving(false));
    if (saved) onClose();
  };

  return (
    <div className="flex flex-col gap-3 rounded-xl border p-3">
      {lines.length > 0 ? (
        <ul className="flex flex-col divide-y">
          {lines.map((line) => (
            <li key={line.key} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5 first:pt-0">
              <div className="min-w-0 flex-1 basis-48">
                <p className="font-medium text-sm">{line.name}</p>
                <p className="text-muted-foreground text-xs tabular-nums">
                  {line.sku ? `${line.sku} · ` : ""}
                  <span className="whitespace-nowrap">{money(line.price)} за шт.</span>
                </p>
              </div>
              <QuantityStepper
                value={line.quantity}
                max={MAX_LINE_QUANTITY}
                ariaLabel={`Количество: ${line.name}`}
                onChange={(quantity) => setLines((current) => setLineQuantity(current, line.key, quantity))}
              />
              <p className="ml-auto min-w-24 text-right font-medium text-sm tabular-nums">
                {money(line.quantity * line.price)}
              </p>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={`Убрать: ${line.name}`}
                onClick={() => setLines((current) => removeLine(current, line.key))}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="py-2 text-muted-foreground text-sm">
          Добавьте хотя бы один товар. Чтобы отменить заказ, удалите продажу или оформите возврат.
        </p>
      )}

      <SaleProductPicker onPick={(product) => setLines((current) => addProduct(current, product))} />

      <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-3">
        <div className="flex flex-col gap-0.5">
          <p className="font-medium text-sm tabular-nums">Итого {money(linesTotal(lines))}</p>
          {sale.channel === "telegram" ? (
            <p className="text-muted-foreground text-xs">Покупатель получит новый состав в Telegram-боте.</p>
          ) : null}
        </div>
        <div className="flex gap-2 max-sm:w-full max-sm:*:flex-1">
          <Button type="button" variant="outline" disabled={saving} onClick={onClose}>
            Отмена
          </Button>
          <Button
            type="button"
            disabled={saving || lines.length === 0 || !linesChanged(sale.items, lines)}
            onClick={() => void save()}
          >
            {saving ? <Spinner data-icon="inline-start" /> : null}
            Сохранить
          </Button>
        </div>
      </div>
    </div>
  );
}
