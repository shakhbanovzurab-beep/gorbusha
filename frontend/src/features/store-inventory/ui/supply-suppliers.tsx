"use client";

import { Switch } from "@/components/ui/switch";
import { integer } from "@/features/store-portal/domain/format";

import type { SupplyOverview, SupplyScope } from "../domain/supply";
import { useSupplyChange } from "../model/use-supply";

const SCOPES: { value: SupplyScope; title: string; hint: string }[] = [
  {
    value: "all",
    title: "Весь ассортимент",
    hint: "Новые товары поставщиков появляются в витрине сами. Лишние можно убрать по одному.",
  },
  {
    value: "selected",
    title: "Только выбранные товары",
    hint: "В витрине лишь то, что вы включили на вкладке «Товары».",
  },
];

/** Весь ассортимент или выбранные товары, и поставщики, которых магазин транслирует. */
export function SupplySuppliers({ overview }: { overview: SupplyOverview }) {
  const change = useSupplyChange();
  const off = overview.suppliers.filter((supplier) => !supplier.enabled).map((supplier) => supplier.id);

  const toggle = (id: string, enabled: boolean) =>
    change.mutate({ suppliers_off: enabled ? off.filter((item) => item !== id) : [...off, id] });

  return (
    <div className="flex flex-col gap-5 py-1">
      <fieldset disabled={change.isPending} className="flex flex-col gap-2">
        <legend className="mb-2 font-medium text-sm">Что показывать</legend>
        {SCOPES.map((scope) => (
          <label
            key={scope.value}
            className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 has-checked:border-primary has-focus-visible:outline-2 has-focus-visible:outline-ring"
          >
            <input
              type="radio"
              name="supply-scope"
              value={scope.value}
              checked={overview.scope === scope.value}
              onChange={() => change.mutate({ scope: scope.value })}
              className="mt-0.5 size-4 accent-primary outline-none"
            />
            <span className="flex flex-col gap-0.5">
              <span className="font-medium text-sm">{scope.title}</span>
              <span className="text-muted-foreground text-xs">{scope.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>

      <section aria-labelledby="supply-suppliers" className="flex flex-col gap-2">
        <h3 id="supply-suppliers" className="font-medium text-sm">
          Поставщики
        </h3>
        {overview.suppliers.length === 0 ? (
          <p className="text-muted-foreground text-sm">Ни один поставщик пока не опубликовал товары.</p>
        ) : (
          <ul className="divide-y rounded-lg border">
            {overview.suppliers.map((supplier) => (
              <li key={supplier.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                <label htmlFor={`supply-${supplier.id}`} className="min-w-0 text-sm">
                  <span className="block truncate font-medium">{supplier.name}</span>
                  <span className="text-muted-foreground text-xs tabular-nums">Товаров: {integer(supplier.goods)}</span>
                </label>
                <Switch
                  id={`supply-${supplier.id}`}
                  checked={supplier.enabled}
                  disabled={change.isPending}
                  onCheckedChange={(enabled) => toggle(supplier.id, enabled)}
                />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
