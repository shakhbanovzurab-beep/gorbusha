"use client";

import type { ReactNode } from "react";

import { useTranslations } from "use-intl";

import { LoadError } from "@/components/feedback";
import { Skeleton } from "@/components/ui/skeleton";

import type { Plan } from "../domain/contract";
import { plansResource, usePlans } from "../model/plans-resource";
import { PlanTabs } from "./plan-tabs";

/** The free plan is the fallback, not an offer: the page lists paid plans and shows Free only when none is sold. */
function offeredPlans(plans: Plan[]) {
  const paid = plans.filter((plan) => plan.price === null || plan.price.amount_cents > 0);
  return paid.length > 0 ? paid : plans;
}

function Loading() {
  const t = useTranslations("upgrade");
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <span className="sr-only">{t("loading")}</span>
      <Skeleton className="h-112 rounded-xl" />
      <Skeleton className="h-112 rounded-xl" />
      <Skeleton className="h-112 rounded-xl" />
    </div>
  );
}

/**
 * The plans on sale in Individual, Team and Enterprise tabs, the current plan marked, then a full comparison.
 * Лимиты и расход здесь не показываются: они живут только в Settings › Usage.
 */
export function UpgradeScreen() {
  const t = useTranslations("upgrade");
  const state = usePlans();

  let body: ReactNode;
  if (state.status === "loading") body = <Loading />;
  else if (state.status === "error")
    body = <LoadError title={t("loadFailed")} message={state.message} onRetry={() => void plansResource.refresh()} />;
  else {
    const { plans, current_plan_id, seat } = state.data;
    const offered = offeredPlans(plans);
    const seatPlan = seat ? plans.find((p) => p.id === seat.plan_id) : undefined;
    body = (
      <>
        {seat && seatPlan ? (
          <p className="mx-auto max-w-2xl rounded-xl border bg-muted/40 px-4 py-3 text-center text-sm">
            {t.rich("seatNote", {
              workspace: seat.workspace_name,
              plan: seatPlan.name,
              b: (chunks) => <bdi className="font-medium">{chunks}</bdi>,
            })}
          </p>
        ) : null}
        <PlanTabs plans={offered} currentPlanId={current_plan_id} />
      </>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-8">
      <header className="flex flex-col items-center gap-2 pt-2 text-center">
        <h1 className="font-semibold text-2xl tracking-tight sm:text-3xl">{t("title")}</h1>
      </header>
      {body}
    </div>
  );
}
