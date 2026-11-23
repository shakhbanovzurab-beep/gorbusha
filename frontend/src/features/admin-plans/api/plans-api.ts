import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  Plan,
  PlanDeleteResponse,
  PlanDraft,
  PlanPatch,
  PlansResponse,
  PromoCode,
  PromoCodeDraft,
  PromoCodePatch,
  PromoCodesResponse,
} from "../domain/contract";

const planPath = (id: string) => ({ params: { path: { plan_id: id } } });
const promoPath = (id: string) => ({ params: { path: { promo_id: id } } });

export const plansApi = {
  listPlans: (): Promise<PlansResponse> => dataOf(apiClient.GET("/v1/admin/plans")),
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
  listPromos: (): Promise<PromoCodesResponse> => dataOf(apiClient.GET("/v1/admin/promo-codes")),
  createPromo: (draft: PromoCodeDraft): Promise<PromoCode> =>
    dataOf(apiClient.POST("/v1/admin/promo-codes", { body: draft })),
  updatePromo: (id: string, patch: PromoCodePatch): Promise<PromoCode> =>
    dataOf(apiClient.PATCH("/v1/admin/promo-codes/{promo_id}", { ...promoPath(id), body: patch })),
  deletePromo: (id: string): Promise<void> =>
    dataOf(apiClient.DELETE("/v1/admin/promo-codes/{promo_id}", promoPath(id))),
};
