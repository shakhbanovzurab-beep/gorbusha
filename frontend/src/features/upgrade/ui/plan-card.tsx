"use client";

import { useState } from "react";

import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

import type { Plan, PlanId } from "../domain/contract";
import { PlanAction } from "./plan-action";
import { SeatPicker } from "./seat-picker";
import { usePlanFormat } from "./use-plan-format";

function Price({ plan, seats }: { plan: Plan; seats: number | null }) {
  const t = useTranslations("upgrade");
  const { price } = usePlanFormat();
  if (!plan.price) {
    return (
      <div className="flex flex-col gap-1">
        <span className="font-semibold text-4xl tracking-tight">{t("card.custom")}</span>
        <span className="text-muted-foreground text-sm">{t("card.tailored")}</span>
      </div>
    );
  }
  // Prices are always per month (`interval: "month"`), the only interval the contract has.
  const { amount_cents: cents, currency } = plan.price;
  let note = t("card.billedMonthly");
  if (cents === 0) note = t("card.freeForever");
  else if (seats !== null) note = t("card.seatsTotal", { total: price(cents * seats, currency), seats });
  return (
    <div className="flex flex-col gap-1">
      <span className="flex items-baseline gap-1">
        <span className="font-semibold text-4xl tracking-tight">{price(cents, currency)}</span>
        <span className="text-muted-foreground text-sm">
          {seats === null ? t("card.perMonth") : t("card.perUserPerMonth")}
        </span>
      </span>
      <span className="text-muted-foreground text-sm tabular-nums">{note}</span>
    </div>
  );
}

type PlanCardProps = { plan: Plan; plans: Plan[]; currentPlanId: PlanId };

export function PlanCard({ plan, plans, currentPlanId }: PlanCardProps) {
  const t = useTranslations("upgrade");
  const current = plan.id === currentPlanId;
  const titleId = `plan-${plan.id}`;
  const [seats, setSeats] = useState(plan.seats?.min ?? 1);
  const perSeat = plan.seats && plan.price ? plan.seats : null;

  return (
    <Card
      aria-labelledby={titleId}
      className={cn("gap-6 px-6 py-6", plan.highlighted && "shadow-md ring-2 ring-primary")}
    >
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between gap-2">
          <h2 id={titleId} className="font-semibold text-lg">
            {plan.name}
          </h2>
          {current ? <Badge variant="secondary">{t("card.yourPlan")}</Badge> : null}
          {!current && plan.highlighted ? <Badge>{t("card.recommended")}</Badge> : null}
        </div>
        {plan.tagline ? (
          <p className="text-muted-foreground text-sm" dir="auto">
            {plan.tagline}
          </p>
        ) : null}
      </div>
      <Price plan={plan} seats={perSeat ? seats : null} />
      {perSeat && !current ? (
        <SeatPicker id={`${titleId}-seats`} value={seats} min={perSeat.min} max={perSeat.max} onChange={setSeats} />
      ) : null}
      <PlanAction plan={plan} plans={plans} currentPlanId={currentPlanId} seats={perSeat ? seats : undefined} />
    </Card>
  );
}
