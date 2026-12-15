import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { MailDraftBody } from "../domain/types";
import { portalRole } from "./mail-api";

const headers = () => ({ "X-Portal-Role": portalRole() }) as const;
const draft = (draft_id: string) => ({ params: { path: { draft_id } }, headers: headers() });

/** Черновики живут на сервере: автосохранение, файлы и отправка идут через них. */
export const draftsApi = {
  list: () => dataOf(apiClient.GET("/v1/mail/drafts", { headers: headers() })),
  create: (body: MailDraftBody) => dataOf(apiClient.POST("/v1/mail/drafts", { headers: headers(), body })),
  get: (id: string) => dataOf(apiClient.GET("/v1/mail/drafts/{draft_id}", draft(id))),
  save: (id: string, body: MailDraftBody, version: number) =>
    dataOf(apiClient.PUT("/v1/mail/drafts/{draft_id}", { ...draft(id), body: { ...body, version } })),
  remove: (id: string) => dataOf(apiClient.DELETE("/v1/mail/drafts/{draft_id}", draft(id))),
  attach: (id: string, upload_id: string, inline: boolean) =>
    dataOf(apiClient.POST("/v1/mail/drafts/{draft_id}/files", { ...draft(id), body: { upload_id, inline } })),
  detach: (id: string, file_id: string) =>
    dataOf(
      apiClient.DELETE("/v1/mail/drafts/{draft_id}/files/{file_id}", {
        headers: headers(),
        params: { path: { draft_id: id, file_id } },
      }),
    ),
  fileLink: (id: string, file_id: string) =>
    dataOf(
      apiClient.GET("/v1/mail/drafts/{draft_id}/files/{file_id}", {
        headers: headers(),
        params: { path: { draft_id: id, file_id } },
      }),
    ),
  send: (id: string) => dataOf(apiClient.POST("/v1/mail/drafts/{draft_id}/send", draft(id))),
};
