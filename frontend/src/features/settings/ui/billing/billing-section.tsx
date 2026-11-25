"use client";

import { CircleArrowUp } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Plan } from "@/features/upgrade/domain/contract";
import { plansResource, usePlans } from "@/features/upgrade/model/plans-resource";
import { usePlanFormat } from "@/features/upgrade/ui/use-plan-format";
import { Link } from "@/lib/navigation";
import { usePanel } from "@/lib/panel-context";

import { useSettingsDialog } from "../../model/dialog-store";
import { SectionState } from "../section-state";

/** The account's plan and the way to change it; cards and invoices wait for an acquirer. */
function BillingContent({ plan }: { plan: Plan }) {
  const t = useTranslations("settingsBilling");
  const { price: formatPrice } = usePlanFormat();
  const close = useSettingsDialog((s) => s.close);
  const panel = usePanel();
  const paid = plan.price !== null && plan.price.amount_cents > 0;
  const interval = paid && plan.price ? plan.price.interval : "none";

  return (
    <div className="flex flex-col gap-4 rounded-xl border p-5 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex flex-col gap-1">
        <span className="flex items-center gap-2 font-medium">
          {t("plan.name", { plan: plan.name })}
          <Badge variant="secondary" className="rounded-md">
            {t("plan.current")}
          </Badge>
        </span>
        <span className="text-muted-foreground text-sm">
          {t("plan.price", {
            interval,
            price: paid && plan.price ? formatPrice(plan.price.amount_cents, plan.price.currency) : "",
          })}
        </span>
      </div>
      <Button asChild>
        <Link href={panel === "store" ? "/store/upgrade" : "/app/upgrade"} onClick={close}>
          <CircleArrowUp data-icon="inline-start" />
          {t("plan.upgrade")}
        </Link>
      </Button>
    </div>
  );
}

export function BillingSection() {
  const state = usePlans();
  return (
    <SectionState state={state} onRetry={() => void plansResource.refresh()}>
      {(data) => {
        const plan = data.plans.find((item) => item.id === (data.seat?.plan_id ?? data.current_plan_id));
        return plan ? <BillingContent plan={plan} /> : null;
      }}
    </SectionState>
  );
}
