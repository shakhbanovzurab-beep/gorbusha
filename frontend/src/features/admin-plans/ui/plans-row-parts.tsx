"use client";

import { Archive, ArchiveRestore, MoreHorizontal, Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Switch } from "@/components/ui/switch";

import { CURRENCIES, type Plan } from "../domain/contract";
import { formatInteger, formatPrices } from "../domain/format";
import { restorePlan, setPlanActive } from "../model/plan-actions";

/** "120 мин", "без лимита", "нет". */
function limitText(value: number | null, unit: string) {
  if (value === null) return "без лимита";
  if (value === 0) return "нет";
  return `${unit === "МБ" && value % 1024 === 0 ? `${formatInteger(value / 1024)} ГБ` : `${formatInteger(value)} ${unit}`}`;
}

export function LimitsCell({ plan }: { plan: Plan }) {
  const { limits } = plan;
  return (
    <div className="flex flex-col gap-0.5 text-xs">
      <span>Встречи: {limitText(limits.meeting_minutes_per_month, "мин/мес")}</span>
      <span className="text-muted-foreground">
        Файлы: {limitText(limits.file_manager_gb, "ГБ")} · База знаний: {limitText(limits.knowledge_base_mb, "МБ")}
      </span>
    </div>
  );
}

export function PriceCell({ plan }: { plan: Plan }) {
  if (plan.custom_pricing) return <span>По договорённости</span>;
  const free = CURRENCIES.every((c) => plan.price_monthly[c] === 0 && plan.price_yearly[c] === 0);
  if (free) return <span>Бесплатно</span>;
  return (
    <div className="flex flex-col gap-0.5 tabular-nums sm:whitespace-nowrap">
      <span>{formatPrices(plan.price_monthly)} / мес</span>
      <span className="text-muted-foreground text-xs">{formatPrices(plan.price_yearly)} / год</span>
    </div>
  );
}

export type PlanRowProps = { plan: Plan; onEdit: (plan: Plan) => void; onRemove: (plan: Plan) => void };

export function PlanRowMenu({ plan, onEdit, onRemove }: PlanRowProps) {
  const archivable = plan.subscribers > 0;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={`Действия с тарифом «${plan.name}»`}>
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {plan.archived ? (
          <DropdownMenuItem onSelect={() => void restorePlan(plan)}>
            <ArchiveRestore />
            Восстановить
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem onSelect={() => onEdit(plan)}>
            <Pencil />
            Редактировать
          </DropdownMenuItem>
        )}
        {plan.archived && archivable ? null : (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" onSelect={() => onRemove(plan)}>
              {archivable ? <Archive /> : <Trash2 />}
              {archivable ? "В архив" : "Удалить"}
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function PlanActiveSwitch({ plan }: { plan: Plan }) {
  const archivable = plan.archived;
  return (
    <Switch
      checked={plan.is_active}
      disabled={archivable}
      onCheckedChange={(checked) => void setPlanActive(plan, checked)}
      aria-label={`Тариф «${plan.name}» активен`}
    />
  );
}
