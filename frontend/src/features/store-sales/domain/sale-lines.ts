import type { SaleItem } from "./sale";

/** Больше одной строка продажи вместить не может: тот же предел держит сервер. */
export const MAX_LINE_QUANTITY = 9999;

/** Строка состава в правке: у новой ещё нет id, её цену подтвердит сервер. */
export interface SaleLineDraft {
  key: string;
  id: string | null;
  sku: string;
  name: string;
  quantity: number;
  price: number;
}

/** Товар магазина, который добавляют в продажу. */
export interface AddedProduct {
  sku: string;
  name: string;
  price: number;
}

const skuKey = (sku: string) => sku.trim().toLowerCase();

export const draftOf = (items: SaleItem[]): SaleLineDraft[] =>
  items.map(({ id, sku, name, quantity, price }) => ({ key: id, id, sku, name, quantity, price }));

export const setLineQuantity = (lines: SaleLineDraft[], key: string, quantity: number): SaleLineDraft[] =>
  lines.map((line) => (line.key === key ? { ...line, quantity } : line));

export const removeLine = (lines: SaleLineDraft[], key: string): SaleLineDraft[] =>
  lines.filter((line) => line.key !== key);

/** Товар, который уже есть в составе, получает ещё одну штуку, а не вторую строку. */
export function addProduct(lines: SaleLineDraft[], product: AddedProduct): SaleLineDraft[] {
  const sku = skuKey(product.sku);
  const known = lines.find((line) => skuKey(line.sku) === sku);
  if (known) return setLineQuantity(lines, known.key, Math.min(known.quantity + 1, MAX_LINE_QUANTITY));
  return [...lines, { key: `new:${sku}`, id: null, quantity: 1, ...product }];
}

export const linesTotal = (lines: SaleLineDraft[]) => lines.reduce((sum, line) => sum + line.quantity * line.price, 0);

/** Отличается ли правка от сохранённого состава. */
export const linesChanged = (items: SaleItem[], lines: SaleLineDraft[]) =>
  items.length !== lines.length ||
  lines.some((line) => items.find((item) => item.id === line.id)?.quantity !== line.quantity);

/** Тело запроса: прежние строки по id, новые — по артикулу. */
export function linesBody(lines: SaleLineDraft[]) {
  const items: { id: string; quantity: number }[] = [];
  const added: { sku: string; name: string; quantity: number }[] = [];
  for (const { id, sku, name, quantity } of lines) {
    if (id === null) added.push({ sku, name, quantity });
    else items.push({ id, quantity });
  }
  return { items, added };
}
