/** Кто пользуется ключами: поставщик в кабинете `/app` или магазин в `/store`. */
export type ApiAccount = "supplier" | "store";

/** Что ключу разрешено делать; сервер проверяет право на каждом запросе. */
export type ApiScope =
  | "catalog:read"
  | "prices:read"
  | "prices:write"
  | "stock:read"
  | "stock:write"
  | "orders:read"
  | "orders:write"
  | "suppliers:read"
  | "stores:read"
  | "sales:read"
  | "sales:write"
  | "webhooks:manage"
  | "telegram:manage";

export type ApiEnvironment = "live" | "test";
export type ApiKeyStatus = "active" | "revoked" | "expired";

export interface ApiKey {
  id: string;
  name: string;
  /** Видимая часть секрета: `sk_live_sup_a1b2…`; сам секрет хранится только в виде хеша. */
  prefix: string;
  environment: ApiEnvironment;
  scopes: ApiScope[];
  status: ApiKeyStatus;
  createdAt: number;
  lastUsedAt: number | null;
  expiresAt: number | null;
  rateLimitPerMinute: number;
  requestCount: number;
}

/** Ключ, показанный один раз сразу после создания: секрет больше нигде не хранится. */
export interface CreatedApiKey extends ApiKey {
  secret: string;
}

export interface ApiKeyDraft {
  name: string;
  scopes: ApiScope[];
  environment: ApiEnvironment;
  expiresInDays: number | null;
  rateLimitPerMinute: number;
}

export interface ApiOverview {
  activeKeys: number;
  requests24h: number;
  errors24h: number;
  webhookEndpoints: number;
  telegramConnected: boolean;
  lastRequestAt: number | null;
  /** Запросы по часам за сутки, от старых к новым. */
  hourly: number[];
}

export interface ApiRequestLog {
  id: string;
  at: number;
  method: string;
  path: string;
  status: number;
  durationMs: number;
  keyId: string | null;
  keyName: string;
  ip: string;
  errorCode: string | null;
  requestId: string;
}

export interface ApiLogsFilter {
  keyId: string | null;
  status: "all" | "success" | "error";
  search: string;
}

export interface ApiLogsPage {
  items: ApiRequestLog[];
  totals: { requests: number; errors: number };
}

export type WebhookEvent =
  | "catalog.price_changed"
  | "catalog.stock_changed"
  | "price_list.updated"
  | "order.created"
  | "order.status_changed"
  | "sale.recorded";

export interface WebhookEndpoint {
  id: string;
  url: string;
  description: string;
  events: WebhookEvent[];
  enabled: boolean;
  secretPrefix: string;
  /** Полный секрет подписи приходит только в ответе на создание; дальше хранится его префикс. */
  secret?: string;
  createdAt: number;
  lastDeliveryAt: number | null;
  failureCount: number;
}

export interface WebhookDraft {
  url: string;
  description: string;
  events: WebhookEvent[];
}

export type DeliveryStatus = "delivered" | "failed" | "pending";

export interface WebhookDelivery {
  id: string;
  endpointId: string;
  event: WebhookEvent;
  at: number;
  status: DeliveryStatus;
  responseStatus: number | null;
  durationMs: number;
  attempts: number;
}

export type TelegramStatus = "disconnected" | "active" | "paused";

export interface TelegramConnection {
  status: TelegramStatus;
  botUsername: string | null;
  botTokenPrefix: string | null;
  webhookUrl: string;
  webhookSecretPrefix: string | null;
  chatId: string | null;
  events: WebhookEvent[];
  lastUpdateAt: number | null;
  mode: "webhook" | "polling";
}

export interface TelegramDraft {
  botToken: string;
  chatId: string;
  events: WebhookEvent[];
  mode: "webhook" | "polling";
}

/** Результат пробного запроса из документации: тот же ответ, что увидит внешний сервис. */
export interface PlaygroundResult {
  status: number;
  durationMs: number;
  requestId: string;
  body: unknown;
}
