import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Поля ручного товара: их нет у закупки, где имя и артикул приходят из заказа. */
export function ManualFields({
  name,
  sku,
  supplierName,
  category,
  purchasePrice,
  onName,
  onSku,
  onSupplierName,
  onCategory,
  onPurchasePrice,
}: {
  name: string;
  sku: string;
  supplierName: string;
  category: string;
  purchasePrice: string;
  onName: (value: string) => void;
  onSku: (value: string) => void;
  onSupplierName: (value: string) => void;
  onCategory: (value: string) => void;
  onPurchasePrice: (value: string) => void;
}) {
  return (
    <>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-name">Название</Label>
        <Input id="edit-name" value={name} onChange={(event) => onName(event.target.value)} required />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-sku">Артикул</Label>
        <Input id="edit-sku" value={sku} onChange={(event) => onSku(event.target.value)} required />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-supplier">Поставщик</Label>
        <Input id="edit-supplier" value={supplierName} onChange={(event) => onSupplierName(event.target.value)} />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-category">Категория</Label>
        <Input
          id="edit-category"
          value={category}
          maxLength={120}
          onChange={(event) => onCategory(event.target.value)}
          placeholder="Например, смартфоны"
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="edit-purchase">Закупка, ₽</Label>
        <Input
          id="edit-purchase"
          type="number"
          min="0"
          step="0.01"
          value={purchasePrice}
          onChange={(event) => onPurchasePrice(event.target.value)}
        />
      </div>
    </>
  );
}
