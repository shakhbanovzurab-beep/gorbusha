import type { ApiEndpointDoc } from "./endpoint-types";
import { both } from "./endpoint-types";

/** Маршруты каталога, цен и остатков. */
export const CATALOG_ENDPOINTS: ApiEndpointDoc[] = [
  {
    id: "catalog-products",
    method: "GET",
    path: "/v1/open/catalog/products",
    scope: "catalog:read",
    group: "Каталог",
    title: "Каталог товаров",
    description:
      "Товары с лучшей ценой, остатком и поставщиком. С supplier_id — лучшая цена выбранного поставщика. Фильтры: query, supplier_id, limit, cursor.",
    accounts: both,
    sampleResponse: {
      items: [
        {
          id: "sup-techno",
          sku: "APL-IP15-128-BLK",
          name: "Apple iPhone 15 128 ГБ",
          brand: "Apple",
          price: 74_990,
          currency: "RUB",
          stock: 12,
          supplier: { id: "sup-techno", name: "ТехноЛайн" },
          updated_at: "2026-11-21T10:12:00Z",
        },
      ],
      next_cursor: null,
    },
  },
  {
    id: "catalog-stock",
    method: "GET",
    path: "/v1/open/catalog/stock",
    scope: "stock:read",
    group: "Каталог",
    title: "Остатки",
    description: "Наличие по каждому предложению. Передавайте sku через запятую, чтобы получить пачку.",
    accounts: both,
    sampleResponse: {
      items: [{ sku: "APL-IP15-128-BLK", stock: 12, updated_at: "2026-11-21T10:12:00Z" }],
    },
  },
  {
    id: "prices-list",
    method: "GET",
    path: "/v1/open/prices",
    scope: "prices:read",
    group: "Каталог",
    title: "Прайс-листы",
    description: "Закупочные цены позиций поставщика и дата обновления. Право доступно только поставщику.",
    accounts: ["supplier"],
    sampleResponse: {
      items: [
        {
          sku: "APL-IP15-128-BLK",
          price: 68_400,
          supplier_id: "sup-techno",
          updated_at: "2026-11-20T18:40:00Z",
        },
      ],
      next_cursor: null,
    },
  },
  {
    id: "prices-update",
    method: "PUT",
    path: "/v1/open/prices/{sku}",
    scope: "prices:write",
    group: "Каталог",
    title: "Обновить цену",
    description: "Меняет закупочную цену позиции в прайсе поставщика и запускает событие price_changed.",
    accounts: ["supplier"],
    requestBody: { price: 67_900 },
    sampleResponse: { sku: "APL-IP15-128-BLK", price: 67_900, updated_at: "2026-11-21T10:20:00Z" },
  },
  {
    id: "stock-update",
    method: "PUT",
    path: "/v1/open/stock/{sku}",
    scope: "stock:write",
    group: "Каталог",
    title: "Обновить остаток",
    description: "Передаёт наличие из склада или Telegram-бота; событие stock_changed уходит подписчикам.",
    accounts: ["supplier"],
    requestBody: { stock: 8 },
    sampleResponse: { sku: "APL-IP15-128-BLK", stock: 8, updated_at: "2026-11-21T10:21:00Z" },
  },
];
