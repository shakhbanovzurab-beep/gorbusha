import type {
  ApiAccount,
  ApiRequestLog,
  TelegramConnection,
  WebhookDelivery,
  WebhookEndpoint,
} from "../domain/contract";
import { type StoredKey, seedKeys } from "./seed-keys";

export interface AccountState {
  keys: StoredKey[];
  logs: ApiRequestLog[];
  webhooks: WebhookEndpoint[];
  deliveries: WebhookDelivery[];
  telegram: TelegramConnection;
}

const now = Date.now();
const hoursAgo = (hours: number) => now - hours * 3_600_000;
const daysAgo = (days: number) => now - days * 86_400_000;

const errorOf = (status: number) => {
  if (status < 400) return null;
  if (status === 403) return "scope_denied";
  if (status === 429) return "rate_limited";
  return "validation_error";
};

const sampleLogs = (account: ApiAccount): ApiRequestLog[] => {
  const supplier = account === "supplier";
  const source: [string, string, number, string, string][] = supplier
    ? [
        ["GET", "/v1/open/catalog/products", 200, "key-sup-erp", "ERP склада"],
        ["GET", "/v1/open/orders", 200, "key-sup-erp", "ERP склада"],
        ["PUT", "/v1/open/stock/SKU-104", 200, "key-sup-tg", "Telegram-бот"],
        ["GET", "/v1/open/prices", 200, "key-sup-erp", "ERP склада"],
        ["PUT", "/v1/open/prices/SKU-12", 422, "key-sup-tg", "Telegram-бот"],
        ["GET", "/v1/open/stores", 200, "key-sup-erp", "ERP склада"],
      ]
    : [
        ["GET", "/v1/open/catalog/products", 200, "key-store-crm", "CRM закупок"],
        ["POST", "/v1/open/orders", 201, "key-store-crm", "CRM закупок"],
        ["GET", "/v1/open/suppliers", 200, "key-store-crm", "CRM закупок"],
        ["GET", "/v1/open/prices", 200, "key-store-report", "Отчётность"],
        ["GET", "/v1/open/orders", 403, "key-store-report", "Отчётность"],
        ["GET", "/v1/open/catalog/products", 429, "key-store-ai", "AI-агент закупщика"],
      ];
  return Array.from({ length: 42 }, (_, index) => {
    const [method, path, status, keyId, keyName] = source[index % source.length];
    const error = errorOf(status);
    return {
      id: `log-${account}-${index}`,
      at: hoursAgo((index % 24) + 0.3 + Math.floor(index / 24) * 6),
      method: String(method),
      path: String(path),
      status,
      durationMs: 24 + ((index * 37) % 180),
      keyId,
      keyName,
      ip: `203.0.113.${10 + (index % 40)}`,
      errorCode: error,
      requestId: `req_${account}_${index.toString(16).padStart(5, "0")}`,
    };
  }).sort((left, right) => right.at - left.at);
};

const WEBHOOKS: Record<ApiAccount, WebhookEndpoint> = {
  supplier: {
    id: "hook-sup-erp",
    url: "https://erp.technoline.ru/hooks/shosai",
    description: "Заказы магазинов в ERP поставщика",
    events: ["order.created", "order.status_changed"],
    enabled: true,
    secretPrefix: "whsec_sup_9c1e…",
    createdAt: daysAgo(70),
    lastDeliveryAt: hoursAgo(2),
    failureCount: 0,
  },
  store: {
    id: "hook-store-crm",
    url: "https://crm.tehnomir.ru/webhooks/shosai",
    description: "Цены и остатки в CRM магазина",
    events: ["catalog.price_changed", "catalog.stock_changed", "price_list.updated"],
    enabled: true,
    secretPrefix: "whsec_store_4f8a…",
    createdAt: daysAgo(48),
    lastDeliveryAt: hoursAgo(0.4),
    failureCount: 2,
  },
};

const deliveries = (endpoint: WebhookEndpoint): WebhookDelivery[] =>
  Array.from({ length: 8 }, (_, index) => {
    const failed = index === 3 || index === 6;
    return {
      id: `del-${endpoint.id}-${index}`,
      endpointId: endpoint.id,
      event: endpoint.events[index % endpoint.events.length],
      at: hoursAgo(index * 5 + 0.5),
      status: failed ? "failed" : "delivered",
      responseStatus: failed ? 503 : 200,
      durationMs: failed ? 2_000 : 90 + ((index * 31) % 240),
      attempts: failed ? 3 : 1,
    };
  });

const telegram = (account: ApiAccount): TelegramConnection =>
  account === "store"
    ? {
        status: "active",
        botUsername: "tehnomir_zakupki_bot",
        botTokenPrefix: "7812…:AAH…",
        webhookUrl: "/v1/telegram/webhook/store",
        webhookSecretPrefix: "tgsec_8f2c…",
        chatId: "-1002418570032",
        events: ["catalog.price_changed", "catalog.stock_changed", "order.status_changed"],
        lastUpdateAt: hoursAgo(0.2),
        mode: "webhook",
      }
    : {
        status: "disconnected",
        botUsername: null,
        botTokenPrefix: null,
        webhookUrl: "/v1/telegram/webhook/supplier",
        webhookSecretPrefix: null,
        chatId: null,
        events: [],
        lastUpdateAt: null,
        mode: "webhook",
      };

export function createSeed(account: ApiAccount): AccountState {
  const webhook = WEBHOOKS[account];
  return {
    keys: seedKeys(account),
    logs: sampleLogs(account),
    webhooks: [{ ...webhook, events: [...webhook.events] }],
    deliveries: deliveries(webhook),
    telegram: telegram(account),
  };
}
