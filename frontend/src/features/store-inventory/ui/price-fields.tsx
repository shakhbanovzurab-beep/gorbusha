import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import type { StoreProduct } from "../domain/product";

interface StockCopy {
  label: string;
  hint: string;
  min?: string;
}

/** Что означает поле остатка; у товара, который есть только у поставщика, своего остатка нет. */
function stockCopy(product: StoreProduct): StockCopy | null {
  if (product.source === "supply") return null;
  if (product.supply) {
    const alone = "Количество единиц на вашем складе.";
    const shared = "Только ваши единицы. Остаток поставщика прибавляется к ним сам и обновляется вместе с его складом.";
    return { label: "Свой остаток", hint: product.supply.broadcast ? shared : alone };
  }
  if (product.source === "manual") {
    return {
      label: "Принято на склад",
      hint: "Продажи вычитаются из этого количества автоматически; остаток не бывает отрицательным.",
      min: "0",
    };
  }
  return { label: "Корректировка остатка", hint: "Остаток = закуплено − продано + корректировка." };
}

/** Цена реализации и остаток одного товара. */
export function PriceFields({
  product,
  retailPrice,
  stock,
  onRetailPrice,
  onStock,
}: {
  product: StoreProduct;
  retailPrice: string;
  stock: string;
  onRetailPrice: (value: string) => void;
  onStock: (value: string) => void;
}) {
  const copy = stockCopy(product);
  return (
    <>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-retail">Цена реализации, ₽</Label>
        <Input
          id="edit-retail"
          type="number"
          min="0"
          step="0.01"
          value={retailPrice}
          onChange={(event) => onRetailPrice(event.target.value)}
        />
        {product.supply?.broadcast ? (
          <p className="text-muted-foreground text-xs">
            Новая цена закрепится и перестанет меняться вместе с ценой поставщика. Чтобы вернуть общую наценку, очистите
            поле.
          </p>
        ) : null}
      </div>

      {copy ? (
        <div className="grid gap-1.5">
          <Label htmlFor="edit-stock">{copy.label}</Label>
          <Input
            id="edit-stock"
            type="number"
            step="1"
            min={copy.min}
            value={stock}
            onChange={(event) => onStock(event.target.value)}
          />
          <p className="text-muted-foreground text-xs">{copy.hint}</p>
        </div>
      ) : null}
    </>
  );
}
