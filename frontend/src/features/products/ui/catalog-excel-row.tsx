import { cn } from "cn";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { Supplier } from "@/features/prices/domain/contracts";
import { catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { priceWithMarkup } from "@/features/prices/domain/markup";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";

import { updateCatalogOffer, updateCatalogProduct } from "../model/catalog-api";
import { setProductOverride } from "../model/markup-api";
import { CountryCodeCell, EditableText, MarkupCell, SaveMark } from "./catalog-excel-cells";
import { CELL, NUMBER } from "./catalog-excel-styles";
import { money, shortDate, stockLabel } from "./format";

/** One offer line of the Excel-like catalogue; product cells repeat and stay editable. */
export function CatalogExcelRow({
  row,
  offer,
  index,
  saving,
  broken,
  suppliers,
  onSave,
}: {
  row: CatalogRow;
  offer: CatalogOffer;
  index: number;
  saving: boolean;
  broken: boolean;
  suppliers: Supplier[];
  onSave: (key: string, work: () => Promise<CatalogRow>) => void;
}) {
  const key = row.product.key;
  const sale = priceWithMarkup(offer.price, row.markup);
  const margin = sale - offer.price;
  const vendorOptions = suppliers.some((item) => item.id === offer.supplierId)
    ? suppliers
    : [{ id: offer.supplierId, name: offer.supplierName }, ...suppliers];

  return (
    <tr
      className={cn(
        "border-b last:border-0 odd:bg-muted/20 hover:bg-muted/40",
        offer.id === row.product.best.id && "bg-emerald-500/5",
      )}
    >
      <td className="px-2 text-end align-middle text-muted-foreground text-xs tabular-nums">
        <SaveMark index={index + 1} saving={saving} broken={broken} />
      </td>
      <td className="min-w-64 px-1 py-1 align-middle">
        <EditableText
          key={row.product.name}
          value={row.product.name}
          label={`Название: ${row.product.name}`}
          maxLength={300}
          bold
          onCommit={(value) => onSave(key, () => updateCatalogProduct(key, { name: value }))}
        />
      </td>
      <td className="px-1 py-1 align-middle">
        <EditableText
          key={row.product.brand}
          value={row.product.brand}
          label={`Бренд: ${row.product.name}`}
          maxLength={120}
          onCommit={(value) => onSave(key, () => updateCatalogProduct(key, { brand: value }))}
        />
      </td>
      <td className="px-1 py-1 align-middle">
        <select
          value={catalogCategoryCode(row.product.category)}
          aria-label={`Категория: ${row.product.name}`}
          onChange={(event) =>
            onSave(key, () => updateCatalogProduct(key, { category: productCategoryOf(event.target.value) }))
          }
          className={cn(CELL, "cursor-pointer")}
        >
          {Object.entries(CATEGORY_LABELS).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </select>
      </td>
      <td className="px-1 py-1 align-middle">
        <EditableText
          key={row.product.storage ?? ""}
          value={row.product.storage ?? ""}
          label={`Память: ${row.product.name}`}
          maxLength={32}
          onCommit={(value) => onSave(key, () => updateCatalogProduct(key, { storage: value }))}
        />
      </td>
      <td className="px-1 py-1 align-middle">
        <EditableText
          key={row.product.color ?? ""}
          value={row.product.color ?? ""}
          label={`Цвет: ${row.product.name}`}
          maxLength={60}
          onCommit={(value) => onSave(key, () => updateCatalogProduct(key, { color: value }))}
        />
      </td>
      <td className="px-1 py-1 align-middle">
        <select
          value={offer.supplierId}
          aria-label={`Поставщик: ${row.product.name}, ${offer.country ?? "без страны"}`}
          onChange={(event) => onSave(key, () => updateCatalogOffer(offer.id, { vendorId: event.target.value }))}
          className={cn(CELL, "cursor-pointer")}
        >
          {vendorOptions.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.name}
            </option>
          ))}
        </select>
      </td>
      <td className="px-1 py-1 align-middle">
        <CountryCodeCell
          value={offer.country}
          label={`Страна: ${row.product.name}, ${offer.supplierName}`}
          onCommit={(country) => onSave(key, () => updateCatalogOffer(offer.id, { country }))}
        />
      </td>
      <td className={cn(NUMBER, "px-2 py-1 align-middle font-medium")}>{money(offer.price)}</td>
      <td className={cn(NUMBER, "px-2 py-1 align-middle text-muted-foreground")}>{stockLabel(offer.stock)}</td>
      <td className="px-2 py-1 align-middle font-mono text-muted-foreground text-xs">{offer.sku ?? "—"}</td>
      <td className="px-1 py-1 align-middle">
        <MarkupCell
          key={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
          value={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
          label={`Наценка, %: ${row.product.name}`}
          onCommit={(value) => onSave(key, () => setProductOverride(key, "percent", value))}
        />
      </td>
      <td className={cn(NUMBER, "px-2 py-1 align-middle font-medium")}>{money(sale)}</td>
      <td
        className={cn(
          NUMBER,
          "px-2 py-1 align-middle",
          margin >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
        )}
      >
        {margin >= 0 ? "+" : ""}
        {money(margin)}
      </td>
      <td className="whitespace-nowrap px-2 py-1 align-middle text-muted-foreground">
        {shortDate(offer.uploadedAt)}
      </td>
    </tr>
  );
}
