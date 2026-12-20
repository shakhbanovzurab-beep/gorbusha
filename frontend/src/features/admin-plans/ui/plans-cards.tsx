"use client";

import { Badge } from "@/components/ui/badge";

import type { Plan } from "../domain/contract";
import { formatInteger } from "../domain/format";
import { LimitsCell, PlanActiveSwitch, PlanRowMenu, type PlanRowProps, PriceCell } from "./plans-row-parts";

/** Тарифы карточками на телефоне и планшете. */
export function PlansCards({ plans, onEdit, onRemove }: { plans: Plan[] } & Omit<PlanRowProps, "plan">) {
  return (
    <ul className="flex flex-col gap-2">
      {plans.map((plan) => (
        <li key={plan.id} className={plan.archived ? "rounded-xl border bg-muted/30 p-3" : "rounded-xl border p-3"}>
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-medium">{plan.name}</span>
                {plan.archived ? <Badge variant="outline">В архиве</Badge> : null}
              </div>
              <span className="text-muted-foreground font-mono text-xs">{plan.slug}</span>
            </div>
            <PlanRowMenu plan={plan} onEdit={onEdit} onRemove={onRemove} />
          </div>
          <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 border-t pt-3 text-sm">
            <div className="col-span-2 flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Цена</dt>
              <dd>
                <PriceCell plan={plan} />
              </dd>
            </div>
            <div className="col-span-2 flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Лимиты</dt>
              <dd>
                <LimitsCell plan={plan} />
              </dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Подписчики</dt>
              <dd className="tabular-nums">{formatInteger(plan.subscribers)}</dd>
            </div>
            <div className="flex items-center justify-between gap-2">
              <dt className="text-muted-foreground text-xs">Активен</dt>
              <dd>
                <PlanActiveSwitch plan={plan} />
              </dd>
            </div>
          </dl>
        </li>
      ))}
    </ul>
  );
}
