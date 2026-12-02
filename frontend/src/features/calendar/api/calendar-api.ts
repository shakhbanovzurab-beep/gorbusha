import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type EventRow = components["schemas"]["EventOut"];
export type EventBody = components["schemas"]["EventIn"];
export type CategoryRow = components["schemas"]["CategoryOut"];
export type CategoryBody = components["schemas"]["CategoryIn"];
export type ReminderRow = components["schemas"]["ReminderOut"];
export type LinkOptionRow = components["schemas"]["LinkOptionOut"];

const headers = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

export const calendarApi = {
  list: async (from: Date, to: Date, q?: string): Promise<EventRow[]> =>
    dataOf(
      apiClient.GET("/v1/calendar/events", {
        headers: headers(),
        params: { query: { from: from.toISOString(), to: to.toISOString(), q: q?.trim() || undefined } },
      }),
    ),
  get: async (id: string): Promise<EventRow> =>
    dataOf(
      apiClient.GET("/v1/calendar/events/{event_id}", {
        headers: headers(),
        params: { path: { event_id: id } },
      }),
    ),
  create: async (body: EventBody): Promise<EventRow> =>
    dataOf(apiClient.POST("/v1/calendar/events", { headers: headers(), body })),
  update: async (id: string, body: EventBody): Promise<EventRow> =>
    dataOf(
      apiClient.PATCH("/v1/calendar/events/{event_id}", {
        headers: headers(),
        params: { path: { event_id: id } },
        body,
      }),
    ),
  remove: async (id: string): Promise<void> => {
    await dataOf(
      apiClient.DELETE("/v1/calendar/events/{event_id}", {
        headers: headers(),
        params: { path: { event_id: id } },
      }),
    );
  },
  categories: async (): Promise<CategoryRow[]> =>
    dataOf(apiClient.GET("/v1/calendar/categories", { headers: headers() })),
  createCategory: async (body: CategoryBody): Promise<CategoryRow> =>
    dataOf(apiClient.POST("/v1/calendar/categories", { headers: headers(), body })),
  updateCategory: async (id: string, body: Partial<CategoryBody>): Promise<CategoryRow> =>
    dataOf(
      apiClient.PATCH("/v1/calendar/categories/{category_id}", {
        headers: headers(),
        params: { path: { category_id: id } },
        body,
      }),
    ),
  removeCategory: async (id: string): Promise<void> => {
    await dataOf(
      apiClient.DELETE("/v1/calendar/categories/{category_id}", {
        headers: headers(),
        params: { path: { category_id: id } },
      }),
    );
  },
  linkOptions: async (type: string): Promise<LinkOptionRow[]> =>
    dataOf(
      apiClient.GET("/v1/calendar/links", {
        headers: headers(),
        params: { query: { type } },
      }),
    ).then((page) => page.items),
  reminders: async (): Promise<ReminderRow[]> =>
    dataOf(apiClient.GET("/v1/calendar/reminders", { headers: headers() })),
  ackReminder: async (id: string): Promise<void> => {
    await dataOf(
      apiClient.POST("/v1/calendar/reminders/{delivery_id}/ack", {
        headers: headers(),
        params: { path: { delivery_id: id } },
      }),
    );
  },
};
