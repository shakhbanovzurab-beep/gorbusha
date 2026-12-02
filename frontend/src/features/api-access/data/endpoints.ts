import type { ApiAccount, ApiScope } from "../domain/contract";

export interface ApiEndpointDoc {
  id: string;
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  scope: ApiScope;
  group: "Каталог" | "Заказы" | "Партнёры";
  title: string;
  description: string;
  accounts: ApiAccount[];
  /** Пробный запрос доступен для безопасных методов: он ничего не меняет на платформе. */
  sampleResponse: unknown;
  requestBody?: unknown;
}

const both: ApiAccount[] = ["supplier", "store"];

/** Описание открытого API: одни и те же маршруты, но набор виден по правам роли. */
export const API_ENDPOINTS: ApiEndpointDoc[] = [
  {
    id: "catalog-products",
    method: "GET",
    path: "/v1/open/catalog/products",
    scope: "catalog:read",
    group: "Каталог",
    title: "Каталог товаров",
    description: "Товары с лучшей ценой, остатком и поставщиком. С supplier_id — лучшая цена выбранного поставщика. Фильтры: query, supplier_id, limit, cursor.",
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
  {
    id: "orders-list",
    method: "GET",
    path: "/v1/open/orders",
    scope: "orders:read",
    group: "Заказы",
    title: "Заказы",
    description: "Заказы магазина или заказы, пришедшие поставщику. Фильтры: status, since, limit.",
    accounts: both,
    sampleResponse: {
      items: [
        {
          id: "0193b2f4-0000-7000-8000-000000002048",
          number: "ЗК-2048",
          store_id: "store-1",
          supplier_id: "sup-techno",
          status: "shipped",
          total: 146_980,
          currency: "RUB",
          created_at: "2026-11-20T09:30:00Z",
          updated_at: "2026-11-21T10:22:00Z",
        },
      ],
      next_cursor: null,
    },
  },
  {
    id: "orders-create",
    method: "POST",
    path: "/v1/open/orders",
    scope: "orders:write",
    group: "Заказы",
    title: "Создать заказ",
    description: "Оформляет заказ у поставщика. Повтор с тем же Idempotency-Key не создаёт второй заказ.",
    accounts: ["store"],
    requestBody: {
      supplier_id: "sup-techno",
      items: [{ sku: "APL-IP15-128-BLK", quantity: 2 }],
      comment: "Доставка на склад до пятницы",
    },
    sampleResponse: {
      id: "0193b2f4-0000-7000-8000-000000002051",
      number: "ЗК-2051",
      store_id: "store-1",
      supplier_id: "sup-techno",
      status: "sent",
      total: 149_980,
      currency: "RUB",
      created_at: "2026-11-21T10:25:00Z",
      updated_at: "2026-11-21T10:25:00Z",
    },
  },
  {
    id: "orders-status",
    method: "PATCH",
    path: "/v1/open/orders/{id}",
    scope: "orders:write",
    group: "Заказы",
    title: "Сменить статус",
    description: "Поставщик подтверждает, собирает и отправляет заказ; магазин может отменить его.",
    accounts: both,
    requestBody: { status: "confirmed" },
    sampleResponse: {
      id: "0193b2f4-0000-7000-8000-000000002048",
      number: "ЗК-2048",
      store_id: "store-1",
      supplier_id: "sup-techno",
      status: "processing",
      total: 146_980,
      currency: "RUB",
      created_at: "2026-11-20T09:30:00Z",
      updated_at: "2026-11-21T10:26:00Z",
    },
  },
  {
    id: "suppliers-list",
    method: "GET",
    path: "/v1/open/suppliers",
    scope: "suppliers:read",
    group: "Партнёры",
    title: "Поставщики",
    description: "Справочник партнёров с условиями доставки, минимальным заказом и рейтингом.",
    accounts: ["store"],
    sampleResponse: {
      items: [
        {
          id: "sup-techno",
          name: "ТехноЛайн",
          city: "Москва",
          rating: 4.9,
          delivery_days: 2,
          min_order: 50_000,
        },
      ],
    },
  },
  {
    id: "stores-list",
    method: "GET",
    path: "/v1/open/stores",
    scope: "stores:read",
    group: "Партнёры",
    title: "Магазины",
    description: "Магазины, которые заказывают у поставщика, и их активность за 30 дней.",
    accounts: ["supplier"],
    sampleResponse: {
      items: [{ id: "store-1", name: "ТехноМир", city: "Москва", orders_30d: 14, total_30d: 2_140_000 }],
    },
  },
  {
    id: "sales-list",
    method: "GET",
    path: "/v1/open/sales",
    scope: "sales:read",
    group: "Заказы",
    title: "Продажи",
    description: "Продажи магазина по каналам и статусам. Фильтры: since, limit, cursor.",
    accounts: ["store"],
    sampleResponse: {
      items: [
        {
          id: "0193b2f4-0000-7000-8000-000000003001",
          number: "ПР-00301",
          store_id: "store-1",
          channel: "site",
          status: "paid",
          total: 24_990,
          occurred_at: "2026-11-21T12:00:00Z",
        },
      ],
      next_cursor: null,
    },
  },
  {
    id: "sales-create",
    method: "POST",
    path: "/v1/open/sales",
    scope: "sales:write",
    group: "Заказы",
    title: "Записать продажу",
    description:
      "Передаёт продажу из сайта, CRM или бота. Повтор с тем же Idempotency-Key и external_id не создаёт вторую.",
    accounts: ["store"],
    requestBody: {
      external_id: "site-1001",
      at: "2026-11-21T12:00:00Z",
      channel: "site",
      customer: "Анна",
      status: "paid",
      items: [{ sku: "APL-IP15-128-BLK", name: "Apple iPhone 15 128 ГБ", quantity: 1, price: 24_990, cost: 20_000 }],
    },
    sampleResponse: {
      id: "0193b2f4-0000-7000-8000-000000003001",
      number: "ПР-00301",
      store_id: "store-1",
      channel: "site",
      status: "paid",
      total: 24_990,
      occurred_at: "2026-11-21T12:00:00Z",
    },
  },
];

export const endpointsFor = (account: ApiAccount) => API_ENDPOINTS.filter((item) => item.accounts.includes(account));
