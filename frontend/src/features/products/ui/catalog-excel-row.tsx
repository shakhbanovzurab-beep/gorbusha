import { VirtualCell } from "@/components/virtual-table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";

import { updateCatalogOffer, updateCatalogProduct } from "../model/catalog-api";
import { CountryCodeCell, EditableNumber, EditableText, SaveMark } from "./catalog-excel-cells";
import { CELL } from "./catalog-excel-styles";
import { shortDate } from "./format";

export interface ExcelLine {
  row: CatalogRow;
  offer: CatalogOffer;
}

/** One offer line of the sheet: product cells change the product, offer cells that offer. */
export function CatalogExcelCells({
  line,
  index,
  saving,
  broken,
  onSave,
}: {
  line: ExcelLine;
  index: number;
  saving: boolean;
  broken: boolean;
  onSave: (key: string, work: () => Promise<CatalogRow>) => void;
}) {
  const { row, offer } = line;
  const { product } = row;
  const key = product.key;
  const name = product.name;
  const editProduct = (changes: Parameters<typeof updateCatalogProduct>[1]) =>
    onSave(key, () => updateCatalogProduct(key, changes));
  const editOffer = (changes: Parameters<typeof updateCatalogOffer>[1]) =>
    onSave(key, () => updateCatalogOffer(offer.id, changes));

  return (
    <>
      <VirtualCell align="end" className="text-muted-foreground text-xs tabular-nums">
        <SaveMark index={index + 1} saving={saving} broken={broken} />
      </VirtualCell>
      <VirtualCell>
        <EditableText
          key={name}
          value={name}
          label={`Название: ${name}`}
          maxLength={300}
          bold
          onCommit={(value) => editProduct({ name: value })}
        />
      </VirtualCell>
      <VirtualCell>
        <EditableText
          key={product.brand}
          value={product.brand}
          label={`Бренд: ${name}`}
          maxLength={120}
          onCommit={(value) => editProduct({ brand: value })}
        />
      </VirtualCell>
      <VirtualCell>
        <select
          value={catalogCategoryCode(product.category)}
          aria-label={`Категория: ${name}`}
          onChange={(event) => editProduct({ category: productCategoryOf(event.target.value) })}
          className={`${CELL} cursor-pointer`}
        >
          {Object.entries(CATEGORY_LABELS).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </select>
      </VirtualCell>
      <VirtualCell>
        <EditableText
          key={product.storage ?? ""}
          value={product.storage ?? ""}
          label={`Память: ${name}`}
          maxLength={32}
          onCommit={(value) => editProduct({ storage: value })}
        />
      </VirtualCell>
      <VirtualCell>
        <EditableText
          key={product.color ?? ""}
          value={product.color ?? ""}
          label={`Цвет: ${name}`}
          maxLength={60}
          onCommit={(value) => editProduct({ color: value })}
        />
      </VirtualCell>
      <VirtualCell align="center">
        <CountryCodeCell
          key={offer.country ?? ""}
          value={offer.country}
          label={`Страна: ${name}`}
          onCommit={(country) => editOffer({ country })}
        />
      </VirtualCell>
      <VirtualCell align="end">
        <EditableNumber
          key={offer.price}
          value={offer.price}
          label={`Закупка: ${name}`}
          onCommit={(price) => (price === null || price <= 0 ? undefined : editOffer({ price }))}
        />
      </VirtualCell>
      <VirtualCell align="end">
        <EditableNumber
          key={row.sale}
          value={row.sale}
          label={`Продажа: ${name}`}
          onCommit={(sale) => (sale === null ? undefined : editProduct({ sale }))}
        />
      </VirtualCell>
      <VirtualCell align="end" className="text-muted-foreground text-sm tabular-nums">
        {Math.round(row.markupPercent)}%
      </VirtualCell>
      <VirtualCell align="end">
        <EditableNumber
          key={offer.stock ?? "none"}
          value={offer.stock}
          label={`Остаток: ${name}`}
          nullable
          whole
          onCommit={(stock) => editOffer({ stock })}
        />
      </VirtualCell>
      <VirtualCell>
        <EditableText
          key={offer.sku ?? ""}
          value={offer.sku ?? ""}
          label={`Артикул: ${name}`}
          maxLength={120}
          onCommit={(sku) => editOffer({ sku: sku || null })}
        />
      </VirtualCell>
      <VirtualCell className="whitespace-nowrap text-muted-foreground text-sm">
        {shortDate(offer.uploadedAt)}
      </VirtualCell>
    </>
  );
}
