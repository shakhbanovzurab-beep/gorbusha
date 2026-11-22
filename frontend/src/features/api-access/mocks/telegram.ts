import type { ApiAccount, TelegramConnection, TelegramDraft, WebhookEvent } from "../domain/contract";
import { MockApiError, stateOf } from "./registry";

const EVENTS: WebhookEvent[] = [
  "catalog.price_changed",
  "catalog.stock_changed",
  "price_list.updated",
  "order.created",
  "order.status_changed",
];

export const telegram = (account: ApiAccount): TelegramConnection => stateOf(account).telegram;

/** Подключение бота: токен проверяется по формату, как это сделает вызов getMe на сервере. */
export function connectTelegram(account: ApiAccount, draft: TelegramDraft): TelegramConnection {
  if (!/^\d{6,12}:[A-Za-z0-9_-]{30,}$/.test(draft.botToken.trim()))
    throw new MockApiError(422, "telegram_token_invalid");
  if (!/^-?\d{5,20}$/.test(draft.chatId.trim())) throw new MockApiError(422, "telegram_chat_invalid");
  const events = draft.events.filter((event) => EVENTS.includes(event));
  if (events.length === 0) throw new MockApiError(422, "telegram_events_required");
  const connection = stateOf(account).telegram;
  Object.assign(connection, {
    status: "active",
    botUsername: account === "supplier" ? "shosai_supplier_bot" : "shosai_store_bot",
    botTokenPrefix: `${draft.botToken.slice(0, 4)}…`,
    webhookSecretPrefix: `tgsec_${crypto.randomUUID().slice(0, 4)}…`,
    chatId: draft.chatId.trim(),
    events,
    lastUpdateAt: Date.now(),
    mode: draft.mode,
  });
  return connection;
}

export function pauseTelegram(account: ApiAccount, paused: boolean): TelegramConnection {
  const connection = stateOf(account).telegram;
  if (connection.status === "disconnected") throw new MockApiError(409, "telegram_not_connected");
  connection.status = paused ? "paused" : "active";
  return connection;
}

export function disconnectTelegram(account: ApiAccount): TelegramConnection {
  const connection = stateOf(account).telegram;
  Object.assign(connection, {
    status: "disconnected",
    botUsername: null,
    botTokenPrefix: null,
    webhookSecretPrefix: null,
    chatId: null,
    events: [],
    lastUpdateAt: null,
  });
  return connection;
}
