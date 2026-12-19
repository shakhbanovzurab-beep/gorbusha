import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { Plan, PlanDeleteResponse, PlanDraft, PlanPatch, PlansResponse } from "../domain/contract";

export type PromoCodesResponse = components["schemas"]["PromoCodesView"];

const planPath = (id: string) => ({ params: { path: { plan_id: id } } });

export const plansApi = {
  listPlans: (): Promise<PlansResponse> => dataOf(apiClient.GET("/v1/admin/plans")),
  listPromoCodes: (): Promise<PromoCodesResponse> => dataOf(apiClient.GET("/v1/admin/promo-codes")),
  createPlan: (draft: PlanDraft): Promise<Plan> =>
    dataOf(
      apiClient.POST("/v1/admin/plans", {
        body: {
          ...draft,
          limits: {
            ...draft.limits,
            weekly_frontier_tokens: draft.limits.weekly_frontier_tokens ?? 0,
          },
        },
      }),
    ),
  updatePlan: (id: string, patch: PlanPatch): Promise<Plan> =>
    dataOf(apiClient.PATCH("/v1/admin/plans/{plan_id}", { ...planPath(id), body: patch })),
  deletePlan: (id: string): Promise<PlanDeleteResponse> =>
    dataOf(apiClient.DELETE("/v1/admin/plans/{plan_id}", planPath(id))),
};
