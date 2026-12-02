import type { ApiEndpointDoc } from "./endpoint-types";

/** Справочники партнёров: поставщики для магазина и магазины для поставщика. */
export const PARTNER_ENDPOINTS: ApiEndpointDoc[] = [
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
      items: [
        {
          id: "store-1",
          name: "ТехноМир",
          city: "Москва",
          orders_30d: 14,
          total_30d: 2_140_000,
        },
      ],
    },
  },
];
