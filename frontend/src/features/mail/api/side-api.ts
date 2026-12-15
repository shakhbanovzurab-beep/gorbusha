import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { ContactOrder } from "../domain/types";
import { portalRole } from "./mail-api";

const headers = () => ({ "X-Portal-Role": portalRole() }) as const;

/** Правые панели почты: контакты переписки и события календаря платформы через его HTTP API. */
export const sideApi = {
  contacts: (q: string, order: ContactOrder) =>
    dataOf(apiClient.GET("/v1/mail/contacts", { headers: headers(), params: { query: { q, order } } })),
  dayEvents: (from: Date, to: Date) =>
    dataOf(
      apiClient.GET("/v1/calendar/events", {
        headers: headers(),
        params: { query: { from: from.toISOString(), to: to.toISOString() } },
      }),
    ),
};
