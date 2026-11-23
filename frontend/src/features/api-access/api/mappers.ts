import type { components } from "@/lib/api/generated/schema";

import type {
  ApiEnvironment,
  ApiKey,
  ApiKeyStatus,
  ApiRequestLog,
  DeliveryStatus,
  TelegramConnection,
  TelegramStatus,
  WebhookDelivery,
  WebhookEndpoint,
  WebhookEvent,
} from "../domain/contract";

export type RawKey = components["schemas"]["KeyOut"];
export type RawCreatedKey = components["schemas"]["CreatedKeyOut"];
export type RawOverview = components["schemas"]["OverviewOut"];
export type RawLogPage = components["schemas"]["LogPageOut"];
export type RawWebhook = components["schemas"]["WebhookOut"];
export type RawDelivery = components["schemas"]["DeliveryOut"];
export type RawTelegram = components["schemas"]["TelegramOut"];
export type RawPlayground = components["schemas"]["PlaygroundOut"];

export const mile = (value: string | null | undefined) =>
  value === null || value === undefined ? null : Date.parse(value);

export const keyOf = (row: RawKey): ApiKey => ({
  id: row.id,
  name: row.name,
  prefix: row.prefix,
  environment: row.environment as ApiEnvironment,
  scopes: row.scopes as ApiKey["scopes"],
  status: row.status as ApiKeyStatus,
  createdAt: Date.parse(row.created_at),
  lastUsedAt: mile(row.last_used_at),
  expiresAt: mile(row.expires_at),
  rateLimitPerMinute: row.rate_limit_per_minute,
  requestCount: row.request_count,
});

export const logOf = (row: RawLogPage["items"][number]): ApiRequestLog => ({
  id: row.id,
  at: Date.parse(row.at),
  method: row.method,
  path: row.path,
  status: row.status,
  durationMs: row.duration_ms,
  keyId: row.key_id,
  keyName: row.key_name,
  ip: row.ip ?? "",
  errorCode: row.error_code,
  requestId: row.request_id ?? "",
});

export const webhookOf = (row: RawWebhook): WebhookEndpoint => ({
  id: row.id,
  url: row.url,
  description: row.description,
  events: row.events as WebhookEvent[],
  enabled: row.enabled,
  secretPrefix: row.secret_prefix,
  secret: row.secret ?? undefined,
  createdAt: Date.parse(row.created_at),
  lastDeliveryAt: mile(row.last_delivery_at),
  failureCount: row.failure_count,
});

export const deliveryOf = (row: RawDelivery): WebhookDelivery => ({
  id: row.id,
  endpointId: row.endpoint_id,
  event: row.event as WebhookEvent,
  at: Date.parse(row.at),
  status: row.status as DeliveryStatus,
  responseStatus: row.response_status,
  durationMs: row.duration_ms,
  attempts: row.attempts,
});

export const telegramOf = (row: RawTelegram): TelegramConnection => ({
  status: row.status as TelegramStatus,
  botUsername: row.bot_username,
  botTokenPrefix: row.bot_token_prefix,
  webhookUrl: row.webhook_url,
  webhookSecretPrefix: row.webhook_secret_prefix,
  chatId: row.chat_id,
  events: row.events as WebhookEvent[],
  lastUpdateAt: mile(row.last_update_at),
  mode: row.mode as TelegramConnection["mode"],
});
