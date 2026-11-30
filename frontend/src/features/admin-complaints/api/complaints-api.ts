import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  ComplaintDetail,
  ComplaintFilter,
  ComplaintPage,
  ComplaintStatus,
  HistoryKind,
  SanctionKind,
  TargetFilter,
} from "../domain/complaint";

export const complaintsApi = {
  list: (status: ComplaintFilter, targetType: TargetFilter, query: string): Promise<ComplaintPage> =>
    dataOf(
      apiClient.GET("/v1/admin/complaints", {
        params: {
          query: {
            status,
            ...(targetType === "all" ? {} : { target_type: targetType }),
            ...(query.trim() ? { q: query.trim() } : {}),
          },
        },
      }),
    ),
  get: (id: string): Promise<ComplaintDetail> =>
    dataOf(
      apiClient.GET("/v1/admin/complaints/{complaint_id}", {
        params: { path: { complaint_id: id } },
      }),
    ),
  status: (id: string, status: ComplaintStatus, resolution: string): Promise<ComplaintDetail> =>
    dataOf(
      apiClient.PATCH("/v1/admin/complaints/{complaint_id}", {
        params: { path: { complaint_id: id } },
        body: { status, ...(resolution.trim() ? { resolution } : {}) },
      }),
    ),
  history: (id: string, kind: HistoryKind, body: string): Promise<ComplaintDetail> =>
    dataOf(
      apiClient.POST("/v1/admin/complaints/{complaint_id}/events", {
        params: { path: { complaint_id: id } },
        body: { kind, body },
      }),
    ),
  sanction: (id: string, kind: SanctionKind, reason: string): Promise<ComplaintDetail> =>
    dataOf(
      apiClient.POST("/v1/admin/complaints/{complaint_id}/sanctions", {
        params: { path: { complaint_id: id } },
        body: { kind, reason },
      }),
    ),
};
