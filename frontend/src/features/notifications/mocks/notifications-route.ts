import type { MockRoute } from "@/mocks/routing";
import { JsonResponse } from "@/mocks/runtime";

import type { PushSettings, PushSubscriptionView } from "../domain/contract";

const VAPID_PUBLIC_KEY = "BAdLouQyLdaNb_A2Ke0ok1XP8W-VyRHFo0pQR2d2YGIPSOXrrFGZ0bn5BFx_vEY4XXjengQmLl47OawixxSNNuk";

let settings: PushSettings = {
  push_enabled: true,
  vapid_public_key: VAPID_PUBLIC_KEY,
  preferences: { messages: true, calls: true, orders: true, support: true, announcements: true },
  subscriptions: [],
};
const endpoints = new Map<string, string>();

/** Settings › Notifications in development: preferences, devices and test push answers. */
export const notificationSettingsRoute = {
  GET: () => JsonResponse.json(settings),
  async PATCH(request: Request) {
    const patch = (await request.json()) as Partial<PushSettings["preferences"]>;
    settings = {
      ...settings,
      preferences: {
        ...settings.preferences,
        ...Object.fromEntries(Object.entries(patch).filter(([, value]) => typeof value === "boolean")),
      },
    };
    return JsonResponse.json(settings.preferences);
  },
};

/** Browser subscriptions in development: an in-memory device list. */
export const notificationSubscriptionsRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { device_name?: string | null; endpoint?: string };
    const endpoint = body.endpoint ?? crypto.randomUUID();
    const id = endpoints.get(endpoint) ?? crypto.randomUUID();
    endpoints.set(endpoint, id);
    const existing = settings.subscriptions.find((item) => item.id === id);
    const subscription: PushSubscriptionView = {
      id,
      device_name: body.device_name ?? "",
      created_at: existing?.created_at ?? new Date().toISOString(),
      last_success_at: existing?.last_success_at ?? null,
      last_failure_at: existing?.last_failure_at ?? null,
    };
    const subscriptions = existing
      ? settings.subscriptions.map((item) => (item.id === id ? subscription : item))
      : [...settings.subscriptions, subscription];
    settings = { ...settings, subscriptions };
    return JsonResponse.json(subscription, { status: 201 });
  },
};

export const notificationSubscriptionRoute = {
  async DELETE(_request: Request, context: { params: Promise<Record<string, string>> }) {
    const { id } = await context.params;
    for (const [endpoint, stored] of endpoints) {
      if (stored === id) endpoints.delete(endpoint);
    }
    settings = { ...settings, subscriptions: settings.subscriptions.filter((item) => item.id !== id) };
    return new Response(null, { status: 204 });
  },
};

export const notificationUnsubscribeRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { endpoint?: string };
    const id = body.endpoint ? endpoints.get(body.endpoint) : undefined;
    if (body.endpoint) endpoints.delete(body.endpoint ?? "");
    if (id) {
      settings = {
        ...settings,
        subscriptions: settings.subscriptions.filter((item) => item.id !== id),
      };
    }
    return new Response(null, { status: 204 });
  },
};

export const notificationTestRoute = {
  POST: () => JsonResponse.json({ queued: settings.subscriptions.length > 0 ? 1 : 0 }),
};

export const notificationRoutes: MockRoute[] = [
  {
    path: "/v1/notifications/settings",
    handlers: {
      GET: () => notificationSettingsRoute.GET(),
      PATCH: (request) => notificationSettingsRoute.PATCH(request),
    },
  },
  {
    path: "/v1/notifications/subscriptions",
    handlers: { POST: (request) => notificationSubscriptionsRoute.POST(request) },
  },
  {
    path: "/v1/notifications/subscriptions/:id",
    handlers: { DELETE: (request, context) => notificationSubscriptionRoute.DELETE(request, context) },
  },
  {
    path: "/v1/notifications/unsubscribe",
    handlers: { POST: (request) => notificationUnsubscribeRoute.POST(request) },
  },
  {
    path: "/v1/notifications/test",
    handlers: { POST: () => notificationTestRoute.POST() },
  },
];
