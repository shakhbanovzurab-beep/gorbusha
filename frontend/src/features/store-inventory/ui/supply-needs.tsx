"use client";

import { ChevronDown, ShoppingCart } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { countryName } from "@/features/prices/domain/places";
import { integer, money } from "@/features/store-portal/domain/format";
import { useRouter } from "@/lib/navigation";

import { needsTotal, type SupplyNeed } from "../domain/supply";
import { useDraftNeeds, useSupplyNeeds } from "../model/use-supply";

/** Закупка по заказам покупателей: что купить и у кого. В черновик — одной кнопкой, отправляет человек. */
export function SupplyNeeds() {
  const router = useRouter();
  const needs = useSupplyNeeds(true).data ?? [];
  const draft = useDraftNeeds();
  if (needs.length === 0) return null;
  const total = needsTotal(needs);

  const collect = () =>
    draft.mutate(needs, {
      onSuccess: () =>
        toast.success("Закупка в черновике", {
          description: "Проверьте количество и отправьте заказы поставщикам.",
          action: { label: "Открыть", onClick: () => router.push("/store/orders") },
        }),
    });

  return (
    <Collapsible className="rounded-xl border border-primary/40 bg-card">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
        <ShoppingCart className="size-4 shrink-0 text-primary" aria-hidden="true" />
        <div className="min-w-0 flex-1 basis-56">
          <p className="font-medium text-sm">К закупке по заказам покупателей</p>
          <p className="text-muted-foreground text-xs tabular-nums">
            {integer(total.units)} шт на {money(total.sum)}
            {total.missing > 0 ? ` · нет у поставщиков: ${integer(total.missing)} шт` : ""}
          </p>
        </div>
        <CollapsibleTrigger asChild>
          <Button type="button" size="sm" variant="ghost" className="group">
            Состав
            <ChevronDown className="transition-transform group-data-[state=open]:rotate-180 motion-reduce:transition-none" />
          </Button>
        </CollapsibleTrigger>
        <Button type="button" size="sm" onClick={collect} disabled={draft.isPending || total.units === 0}>
          {draft.isPending ? "Собираем…" : "В черновик закупки"}
        </Button>
      </div>
      <CollapsibleContent>
        <ul className="divide-y border-t text-sm">
          {needs.map((need) => (
            <NeedRow key={need.sku} need={need} />
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}

function NeedRow({ need }: { need: SupplyNeed }) {
  return (
    <li className="flex flex-col gap-1 px-4 py-2.5">
      <p className="flex justify-between gap-3">
        <span className="min-w-0 break-words font-medium">
          {need.name}
          {need.country ? (
            <span className="font-normal text-muted-foreground"> · {countryName(need.country)}</span>
          ) : null}
        </span>
        <span className="shrink-0 tabular-nums">{integer(need.quantity)} шт</span>
      </p>
      {need.lines.map((line) => (
        <p key={line.productId} className="flex justify-between gap-3 text-muted-foreground text-xs">
          <span className="min-w-0 truncate">{line.supplierName}</span>
          <span className="shrink-0 tabular-nums">
            {integer(line.quantity)} × {money(line.price)}
          </span>
        </p>
      ))}
      {need.missing > 0 ? (
        <p className="text-destructive text-xs">Нет у выбранных поставщиков: {integer(need.missing)} шт</p>
      ) : null}
    </li>
  );
}
