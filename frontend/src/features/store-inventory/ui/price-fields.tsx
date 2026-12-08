import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Цена реализации и остаток: общие поля закупки и ручного товара. */
export function PriceFields({
  retailPrice,
  stockAdjustment,
  manual,
  onRetailPrice,
  onStockAdjustment,
}: {
  retailPrice: string;
  stockAdjustment: string;
  manual: boolean;
  onRetailPrice: (value: string) => void;
  onStockAdjustment: (value: string) => void;
}) {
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
      </div>

      <div className="grid gap-1.5">
        <Label htmlFor="edit-stock">{manual ? "Принято на склад" : "Корректировка остатка"}</Label>
        <Input
          id="edit-stock"
          type="number"
          step="1"
          min={manual ? "0" : undefined}
          value={stockAdjustment}
          onChange={(event) => onStockAdjustment(event.target.value)}
        />
        <p className="text-muted-foreground text-xs">
          {manual
            ? "Продажи вычитаются из этого количества автоматически; остаток не бывает отрицательным."
            : "Остаток = закуплено − продано + корректировка."}
        </p>
      </div>
    </>
  );
}
