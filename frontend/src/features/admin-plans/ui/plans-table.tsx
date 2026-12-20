"use client";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useIsMobile } from "@/hooks/use-mobile";

import type { Plan } from "../domain/contract";
import { formatInteger } from "../domain/format";
import { PlansCards } from "./plans-cards";
import { LimitsCell, PlanActiveSwitch, PlanRowMenu, type PlanRowProps, PriceCell } from "./plans-row-parts";

function PlanRow({ plan, onEdit, onRemove }: PlanRowProps) {
  return (
    <TableRow className={plan.archived ? "bg-muted/30" : undefined}>
      <TableCell className="min-w-56">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium">{plan.name}</span>
            {plan.archived ? <Badge variant="outline">В архиве</Badge> : null}
          </div>
          <span className="text-muted-foreground font-mono text-xs">{plan.slug}</span>
        </div>
      </TableCell>
      <TableCell>
        <PriceCell plan={plan} />
      </TableCell>
      <TableCell className="min-w-56">
        <LimitsCell plan={plan} />
      </TableCell>
      <TableCell className="text-right tabular-nums">{formatInteger(plan.subscribers)}</TableCell>
      <TableCell>
        <PlanActiveSwitch plan={plan} />
      </TableCell>
      <TableCell className="w-10 text-right">
        <PlanRowMenu plan={plan} onEdit={onEdit} onRemove={onRemove} />
      </TableCell>
    </TableRow>
  );
}

export function PlansTable({ plans, onEdit, onRemove }: { plans: Plan[] } & Omit<PlanRowProps, "plan">) {
  const mobile = useIsMobile();
  if (mobile) return <PlansCards plans={plans} onEdit={onEdit} onRemove={onRemove} />;
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table className="**:data-[slot='table-cell']:px-4 **:data-[slot='table-head']:px-4">
        <TableHeader className="bg-muted/40">
          <TableRow>
            <TableHead>Тариф</TableHead>
            <TableHead>Цена</TableHead>
            <TableHead>Лимиты</TableHead>
            <TableHead className="text-right">Подписчики</TableHead>
            <TableHead>Активен</TableHead>
            <TableHead className="w-10">
              <span className="sr-only">Действия</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {plans.map((plan) => (
            <PlanRow key={plan.id} plan={plan} onEdit={onEdit} onRemove={onRemove} />
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
