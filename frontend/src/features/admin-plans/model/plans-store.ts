"use client";

import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { plansApi } from "../api/plans-api";
import type { Plan } from "../domain/contract";

export const plansResource = inDomain("admin-plans", createPollingResource(plansApi.listPlans));

const bySortOrder = (a: Plan, b: Plan) => a.sort_order - b.sort_order || a.name.localeCompare(b.name, "ru");

/** Puts a saved plan into the list (adding it if new), keeping the pricing-page order. */
export const putPlan = (plan: Plan) =>
  plansResource.update((data) => ({
    plans: [...data.plans.filter((p) => p.id !== plan.id), plan].toSorted(bySortOrder),
  }));

export const dropPlan = (id: string) =>
  plansResource.update((data) => ({ plans: data.plans.filter((p) => p.id !== id) }));
