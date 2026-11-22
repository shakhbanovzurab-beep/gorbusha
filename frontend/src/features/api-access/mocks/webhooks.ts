import type { ApiAccount, WebhookDelivery, WebhookDraft, WebhookEndpoint, WebhookEvent } from "../domain/contract";
import { MockApiError, stateOf } from "./registry";

const EVENTS: WebhookEvent[] = [
  "catalog.price_changed",
  "catalog.stock_changed",
  "price_list.updated",
  "order.created",
  "order.status_changed",
];

export const listWebhooks = (account: ApiAccount): WebhookEndpoint[] => stateOf(account).webhooks;

export function createWebhook(account: ApiAccount, draft: WebhookDraft): WebhookEndpoint {
  let url: URL;
  try {
    url = new URL(draft.url);
  } catch {
    throw new MockApiError(422, "webhook_url_invalid");
  }
  if (!["http:", "https:"].includes(url.protocol)) throw new MockApiError(422, "webhook_url_invalid");
  const events = draft.events.filter((event) => EVENTS.includes(event));
  if (events.length === 0) throw new MockApiError(422, "webhook_events_required");
  const secret = `whsec_${crypto.randomUUID().replaceAll("-", "")}`;
  const endpoint: WebhookEndpoint = {
    id: `hook-${crypto.randomUUID()}`,
    url: url.toString(),
    description: draft.description.trim(),
    events,
    enabled: true,
    secret,
    secretPrefix: `${secret.slice(0, 12)}…`,
    createdAt: Date.now(),
    lastDeliveryAt: null,
    failureCount: 0,
  };
  stateOf(account).webhooks.unshift(endpoint);
  return endpoint;
}

export function updateWebhook(
  account: ApiAccount,
  id: string,
  patch: { enabled?: boolean; events?: string[] },
): WebhookEndpoint {
  const endpoint = stateOf(account).webhooks.find((item) => item.id === id);
  if (!endpoint) throw new MockApiError(404, "webhook_not_found");
  if (patch.enabled !== undefined) endpoint.enabled = patch.enabled;
  if (patch.events !== undefined) {
    const events = patch.events.filter((event): event is WebhookEvent => EVENTS.includes(event as WebhookEvent));
    if (events.length === 0) throw new MockApiError(422, "webhook_events_required");
    endpoint.events = events;
  }
  return endpoint;
}

export function deleteWebhook(account: ApiAccount, id: string): void {
  const state = stateOf(account);
  if (!state.webhooks.some((item) => item.id === id)) throw new MockApiError(404, "webhook_not_found");
  state.webhooks = state.webhooks.filter((item) => item.id !== id);
  state.deliveries = state.deliveries.filter((item) => item.endpointId !== id);
}

const deliveriesOf = (account: ApiAccount, endpointId: string): WebhookDelivery[] =>
  stateOf(account).deliveries.filter((item) => item.endpointId === endpointId);

export const deliveries = deliveriesOf;

/**
 * Событие платформы: включённые вебхуки получают доставку сразу. В примерном API получатель всегда отвечает
 * 200; настоящий сервис повторит ошибку до трёх раз и покажет код ответа в истории.
 */
export function emitEvent(account: ApiAccount, event: WebhookEvent): WebhookDelivery[] {
  const state = stateOf(account);
  const at = Date.now();
  const created = state.webhooks
    .filter((endpoint) => endpoint.enabled && endpoint.events.includes(event))
    .map((endpoint) => {
      const delivery: WebhookDelivery = {
        id: `del-${crypto.randomUUID()}`,
        endpointId: endpoint.id,
        event,
        at,
        status: "delivered",
        responseStatus: 200,
        durationMs: 60 + Math.round(Math.random() * 140),
        attempts: 1,
      };
      endpoint.lastDeliveryAt = at;
      return delivery;
    });
  state.deliveries = [...created, ...state.deliveries];
  return created;
}

/** Пробная доставка: подпись и повторы как у настоящего вебхука, но получатель — пример. */
export function testWebhook(account: ApiAccount, id: string): WebhookDelivery {
  const state = stateOf(account);
  const endpoint = state.webhooks.find((item) => item.id === id);
  if (!endpoint) throw new MockApiError(404, "webhook_not_found");
  const delivery: WebhookDelivery = {
    id: `del-${crypto.randomUUID()}`,
    endpointId: endpoint.id,
    event: endpoint.events[0] ?? "order.created",
    at: Date.now(),
    status: "delivered",
    responseStatus: 200,
    durationMs: 110 + Math.round(Math.random() * 120),
    attempts: 1,
  };
  state.deliveries = [delivery, ...state.deliveries];
  endpoint.lastDeliveryAt = delivery.at;
  return delivery;
}
