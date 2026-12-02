import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { ApiAccount } from "../domain/contract";
import type {
  ShopBotOrder,
  ShopBotOrderPage,
  ShopBotSettings,
  ShopBotSettingsDraft,
} from "../domain/shop-bot";
import { mile } from "./mappers";

type RawSettings = components["schemas"]["SettingsOut"];
type RawOrder = components["schemas"]["ShopOrderOut"];
type RawOrderPage = components["schemas"]["ShopOrderPageOut"];

const headers = (account: ApiAccount) => ({ "X-Portal-Role": account }) as const;

const settingsOf = (row: RawSettings): ShopBotSettings => ({
  enabled: row.enabled,
  title: row.title,
  description: row.description,
  managerChatId: row.manager_chat_id,
  contactPhone: row.contact_phone,
  paymentTerms: row.payment_terms,
  deliveryTerms: row.delivery_terms,
});

const orderOf = (row: RawOrder): ShopBotOrder => ({
  id: row.id,
  number: row.number,
  status: row.status as ShopBotOrder["status"],
  customerName: row.customer_name,
  phone: row.phone,
  telegramUserId: row.telegram_user_id,
  address: row.address,
  comment: row.comment,
  total: Number(row.total),
  currency: row.currency,
  createdAt: mile(row.created_at) ?? 0,
  items: row.items.map((item) => ({
    sku: item.sku,
    name: item.name,
    price: Number(item.price),
    quantity: item.quantity,
    total: Number(item.total),
  })),
});

export const shopBotApi = {
  settings: async (account: ApiAccount) =>
    dataOf<RawSettings>(apiClient.GET("/v1/shop-bot", { headers: headers(account) })).then(
      settingsOf,
    ),

  save: async (account: ApiAccount, draft: ShopBotSettingsDraft) =>
    dataOf<RawSettings>(
      apiClient.PATCH("/v1/shop-bot", { headers: headers(account), body: draft }),
    ).then(settingsOf),

  orders: async (account: ApiAccount, status?: string, cursor?: string) =>
    dataOf<RawOrderPage>(
      apiClient.GET("/v1/shop-bot/orders", {
        headers: headers(account),
        params: { query: { status, cursor, limit: 50 } },
      }),
    ).then(
      (page): ShopBotOrderPage => ({
        items: page.items.map(orderOf),
        nextCursor: page.next_cursor,
      }),
    ),

  order: async (account: ApiAccount, id: string) =>
    dataOf<RawOrder>(
      apiClient.GET("/v1/shop-bot/orders/{order_id}", {
        headers: headers(account),
        params: { path: { order_id: id } },
      }),
    ).then(orderOf),

  changeStatus: async (account: ApiAccount, id: string, status: string) =>
    dataOf<RawOrder>(
      apiClient.PATCH("/v1/shop-bot/orders/{order_id}", {
        headers: headers(account),
        params: { path: { order_id: id } },
        body: { status },
      }),
    ).then(orderOf),
};
