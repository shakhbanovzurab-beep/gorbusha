import { integer, money } from "@/features/store-portal/domain/format";

import { type StoreSale, saleCost, saleMargin, saleTotal, saleUnits } from "../domain/sale";

/** Деньги продажи: сумма крупно, под ней — из чего она сложилась. */
export function SaleMoney({ sale }: { sale: StoreSale }) {
  const parts = [
    { label: "Закупка", value: money(saleCost(sale)) },
    { label: "Маржа", value: money(saleMargin(sale)) },
    { label: "Товаров", value: `${integer(saleUnits(sale))} шт.` },
  ];
  return (
    <section className="flex flex-col gap-3 rounded-xl border bg-muted/20 p-3 sm:p-4">
      <div className="flex flex-col gap-0.5">
        <h3 className="text-muted-foreground text-xs">Сумма продажи</h3>
        <p className="font-semibold text-2xl tabular-nums tracking-tight">{money(saleTotal(sale))}</p>
      </div>
      <dl className="grid grid-cols-[auto_auto_auto] justify-between gap-3 border-t pt-3 sm:grid-cols-3">
        {parts.map((part) => (
          <div key={part.label} className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-muted-foreground text-xs">{part.label}</dt>
            <dd className="font-medium text-sm tabular-nums">{part.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
