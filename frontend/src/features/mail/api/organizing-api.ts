import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { LabelColor } from "../domain/types";
import { portalRole } from "./mail-api";

const headers = () => ({ "X-Portal-Role": portalRole() }) as const;

export const organizingApi = {
  createLabel: (name: string, color: LabelColor) =>
    dataOf(apiClient.POST("/v1/mail/labels", { headers: headers(), body: { name, color } })),
  editLabel: (label_id: string, body: { name?: string; color?: LabelColor }) =>
    dataOf(apiClient.PATCH("/v1/mail/labels/{label_id}", { headers: headers(), params: { path: { label_id } }, body })),
  deleteLabel: (label_id: string) =>
    dataOf(apiClient.DELETE("/v1/mail/labels/{label_id}", { headers: headers(), params: { path: { label_id } } })),
  createFolder: (name: string) => dataOf(apiClient.POST("/v1/mail/folders", { headers: headers(), body: { name } })),
  renameFolder: (folder_id: string, name: string) =>
    dataOf(
      apiClient.PATCH("/v1/mail/folders/{folder_id}", {
        headers: headers(),
        params: { path: { folder_id } },
        body: { name },
      }),
    ),
  deleteFolder: (folder_id: string) =>
    dataOf(apiClient.DELETE("/v1/mail/folders/{folder_id}", { headers: headers(), params: { path: { folder_id } } })),
};
