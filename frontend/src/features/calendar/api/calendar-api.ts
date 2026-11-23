import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type EventRow = components["schemas"]["EventOut"];
export type EventBody = components["schemas"]["EventIn"];

const headers = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

export const calendarApi = {
  list: async (from: Date, to: Date): Promise<EventRow[]> =>
    dataOf(
      apiClient.GET("/v1/calendar/events", {
        headers: headers(),
        params: { query: { from: from.toISOString(), to: to.toISOString() } },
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
};
