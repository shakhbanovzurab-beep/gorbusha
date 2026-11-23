import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { Ticket, TicketCategory, TicketDetail, TicketsResponse, UpdateTicketRequest } from "../domain/contract";

type Detail = components["schemas"]["SupportTicketDetailOut"];

const headers = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

const messageForm = (body: string, files: File[]) => {
  const form = new FormData();
  form.append("body", body);
  for (const file of files) form.append("files", file);
  return form;
};

const detailOf = (row: Detail): TicketDetail => row as unknown as TicketDetail;

export const supportApi = {
  list: async (): Promise<TicketsResponse> => {
    const page = await dataOf(apiClient.GET("/v1/support/tickets", { headers: headers() }));
    return { tickets: page.items as unknown as Ticket[] };
  },
  get: async (id: string) =>
    detailOf(
      await dataOf(
        apiClient.GET("/v1/support/tickets/{ticket_id}", {
          headers: headers(),
          params: { path: { ticket_id: id } },
        }),
      ),
    ),
  create: async (subject: string, category: TicketCategory, body: string, files: File[]) => {
    const form = messageForm(body, files);
    form.append("subject", subject);
    form.append("category", category);
    return detailOf(
      await dataOf(
        apiClient.POST("/v1/support/tickets", {
          headers: headers(),
          body: form as never,
        }),
      ),
    );
  },
  reply: async (id: string, body: string, files: File[]) =>
    detailOf(
      await dataOf(
        apiClient.POST("/v1/support/tickets/{ticket_id}/messages", {
          headers: headers(),
          params: { path: { ticket_id: id } },
          body: messageForm(body, files) as never,
        }),
      ),
    ),
  update: async (id: string, patch: UpdateTicketRequest) =>
    detailOf(
      await dataOf(
        apiClient.PATCH("/v1/support/tickets/{ticket_id}", {
          headers: headers(),
          params: { path: { ticket_id: id } },
          body: patch,
        }),
      ),
    ),
};
