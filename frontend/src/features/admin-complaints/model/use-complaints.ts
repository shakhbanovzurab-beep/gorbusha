"use client";

import { useQuery } from "@tanstack/react-query";

import { liveDomains } from "@/lib/api/query-domains";

import { complaintsApi } from "../api/complaints-api";
import type {
  ComplaintDetail,
  ComplaintFilter,
  ComplaintStatus,
  HistoryKind,
  SanctionKind,
  TargetFilter,
} from "../domain/complaint";

export const complaintsActions = {
  status: (id: string, status: ComplaintStatus, resolution: string): Promise<ComplaintDetail> =>
    complaintsApi.status(id, status, resolution),
  history: (id: string, kind: HistoryKind, body: string): Promise<ComplaintDetail> =>
    complaintsApi.history(id, kind, body),
  sanction: (id: string, kind: SanctionKind, reason: string): Promise<ComplaintDetail> =>
    complaintsApi.sanction(id, kind, reason),
};

export function useComplaintsPage(status: ComplaintFilter, target: TargetFilter, query: string) {
  return useQuery({
    queryKey: ["admin", "complaints", status, target, query],
    queryFn: () => complaintsApi.list(status, target, query),
    meta: liveDomains("admin-complaints"),
  });
}

export function useComplaint(id: string | null) {
  return useQuery({
    queryKey: ["admin", "complaint", id],
    queryFn: () => complaintsApi.get(id as string),
    enabled: id !== null,
    meta: liveDomains("admin-complaints"),
  });
}
