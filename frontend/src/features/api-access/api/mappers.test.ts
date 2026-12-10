import { describe, expect, it } from "vitest";

import { deliveryOf, keyOf, logOf, telegramOf, webhookOf } from "./mappers";

describe("the API-access wire", () => {
  it("maps a key and its timestamps", () => {
    const key = keyOf({
      id: "k-1",
      name: "ERP",
      prefix: "sk_live_sup_a…",
      environment: "live",
      scopes: ["catalog:read"],
      status: "active",
      created_at: "2026-11-23T09:00:00Z",
      last_used_at: null,
      expires_at: null,
      rate_limit_per_minute: 600,
      request_count: 2,
    });

    expect(key).toMatchObject({
      name: "ERP",
      environment: "live",
      scopes: ["catalog:read"],
      rateLimitPerMinute: 600,
      requestCount: 2,
      lastUsedAt: null,
    });
    expect(key.createdAt).toBe(Date.parse("2026-11-23T09:00:00Z"));
  });

  it("maps a log, a webhook, a delivery and Telegram", () => {
    const log = logOf({
      id: "l-1",
      at: "2026-11-23T09:00:00Z",
      method: "GET",
      path: "/v1/open/catalog/products",
      status: 200,
      duration_ms: 12,
      key_id: "k-1",
      key_name: "ERP",
      ip: "203.0.113.42",
      error_code: null,
      request_id: "req-1",
    });
    const hook = webhookOf({
      id: "h-1",
      url: "https://hooks.example/x",
      description: "",
      events: ["order.created"],
      enabled: true,
      secret_prefix: "whsec_abcd…",
      secret: "whsec_full",
      created_at: "2026-11-23T09:00:00Z",
      last_delivery_at: null,
      failure_count: 0,
    });
    const delivery = deliveryOf({
      id: "d-1",
      endpoint_id: "h-1",
      event: "order.created",
      at: "2026-11-23T09:00:00Z",
      status: "pending",
      response_status: null,
      duration_ms: 0,
      attempts: 0,
      error: null,
    });
    const telegram = telegramOf({
      status: "active",
      bot_username: "shop_bot",
      bot_token_prefix: "1234…",
      webhook_url: "https://gorbusha.example/v1/telegram/webhook/a-1",
      webhook_secret_prefix: "tgsec_ab…",
      chat_id: "42",
      events: ["order.created"],
      last_update_at: null,
      mode: "webhook",
    });

    expect(log).toMatchObject({ durationMs: 12, keyName: "ERP", requestId: "req-1" });
    expect(hook).toMatchObject({ secret: "whsec_full", events: ["order.created"] });
    expect(delivery).toMatchObject({ status: "pending", attempts: 0 });
    expect(telegram).toMatchObject({ botUsername: "shop_bot", mode: "webhook" });
  });
});
