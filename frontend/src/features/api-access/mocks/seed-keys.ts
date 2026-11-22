import type { ApiAccount, ApiKey } from "../domain/contract";

export interface StoredKey extends ApiKey {
  /** Полный секрет живёт только в примерном API: в настоящем хранится его хеш. */
  secret: string;
}

const now = Date.now();
const hoursAgo = (hours: number) => now - hours * 3_600_000;
const daysAgo = (days: number) => now - days * 86_400_000;
const prefixOf = (secret: string) => `${secret.slice(0, 15)}…`;

const key = (
  id: string,
  name: string,
  secret: string,
  scopes: ApiKey["scopes"],
  createdAt: number,
  lastUsedAt: number | null,
  requestCount: number,
  environment: ApiKey["environment"] = "live",
  status: ApiKey["status"] = "active",
): StoredKey => ({
  id,
  name,
  secret,
  prefix: prefixOf(secret),
  environment,
  scopes,
  status,
  createdAt,
  lastUsedAt,
  expiresAt: null,
  rateLimitPerMinute: environment === "live" ? 600 : 60,
  requestCount,
});

const SUPPLIER_KEYS: StoredKey[] = [
  key(
    "key-sup-erp",
    "ERP склада",
    "sk_live_sup_7f3a9c2d4e6b8a10",
    ["catalog:read", "prices:read", "prices:write", "stock:read", "stock:write", "orders:read", "webhooks:manage"],
    daysAgo(84),
    hoursAgo(1),
    18_420,
  ),
  key(
    "key-sup-tg",
    "Telegram-бот",
    "sk_test_sup_2b8c4d6e8f0a1c3e",
    ["prices:write", "stock:write", "orders:read", "telegram:manage"],
    daysAgo(21),
    hoursAgo(3),
    2_130,
    "test",
  ),
  key(
    "key-sup-old",
    "Старый интегратор",
    "sk_live_sup_9a8b7c6d5e4f3a2b",
    ["catalog:read", "orders:read"],
    daysAgo(240),
    daysAgo(120),
    640,
    "live",
    "revoked",
  ),
];

const STORE_KEYS: StoredKey[] = [
  key(
    "key-store-crm",
    "CRM закупок",
    "sk_live_store_4c2e8a1f9b7d3e50",
    ["catalog:read", "prices:read", "orders:read", "orders:write", "suppliers:read", "webhooks:manage"],
    daysAgo(56),
    hoursAgo(0.2),
    9_870,
  ),
  key(
    "key-store-report",
    "Отчётность",
    "sk_live_store_6d4f2a0c8e1b9d70",
    ["catalog:read", "prices:read", "suppliers:read"],
    daysAgo(12),
    daysAgo(2),
    410,
  ),
  key(
    "key-store-ai",
    "AI-агент закупщика",
    "sk_test_store_1a3c5e7f9b2d4c60",
    ["catalog:read", "suppliers:read", "orders:write"],
    daysAgo(5),
    hoursAgo(5),
    96,
    "test",
  ),
];

export const seedKeys = (account: ApiAccount): StoredKey[] =>
  (account === "supplier" ? SUPPLIER_KEYS : STORE_KEYS).map((item) => ({ ...item, scopes: [...item.scopes] }));
