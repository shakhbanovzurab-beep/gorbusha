import type { PriceList, Supplier } from "../domain/contracts";

const DAY = 86_400_000;

const daysAgo = (days: number) => new Date(Date.now() - days * DAY).toISOString();

/** The suppliers a fresh account starts with, so the demo has something to compare. */
export const DEMO_SUPPLIERS: Supplier[] = [
  { id: "sup-techno", name: "ОсОО «ТехноЛайн»" },
  { id: "sup-smirnov", name: "ИП Смирнов А. В." },
  { id: "sup-global", name: "Global Devices LLC" },
];

/** Three imported price lists, one per real file: the tabular price list, the pre-order list and the stock list. */
export const DEMO_PRICE_LISTS: PriceList[] = [
  {
    id: "price-techno-nov",
    kind: "price",
    file_name: "price_list_13_11.xlsx",
    file_size: 36303,
    supplier_id: "sup-techno",
    comment: "Прайс от 13.11, Apple",
    items_count: 329,
    uploaded_at: daysAgo(2),
    status: "ready",
  },
  {
    id: "price-smirnov-predzakaz",
    kind: "preorder",
    file_name: "predzakaz_12_11.xlsx",
    file_size: 45051,
    supplier_id: "sup-smirnov",
    comment: "Предзаказ: Apple и Samsung",
    items_count: 818,
    uploaded_at: daysAgo(5),
    status: "ready",
  },
  {
    id: "price-global-stock",
    kind: "stock",
    file_name: "v_nalichii_16_11.xlsx",
    file_size: 11360,
    supplier_id: "sup-global",
    comment: "Наличие на 16.11",
    items_count: 116,
    uploaded_at: daysAgo(1),
    status: "ready",
  },
];
