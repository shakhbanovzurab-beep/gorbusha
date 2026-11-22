import { Card } from "@/components/ui/card";
import { ORDER_STATUS_LABELS } from "@/features/commerce/domain/orders";
import { STORE_ORDER_STATUS_LABELS } from "@/features/store-orders/domain/order";
import { moment, money } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

function FlowList({
  title,
  description,
  rows,
}: {
  title: string;
  description: string;
  rows: { id: string; number: string; party: string; amount: number; status: string; createdAt: number }[];
}) {
  return (
    <section className="flex flex-col gap-2">
      <div>
        <h2 className="font-medium text-sm">{title}</h2>
        <p className="text-muted-foreground text-xs">{description}</p>
      </div>
      {rows.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-6 text-center text-muted-foreground text-sm">
          За выбранный период заказов нет.
        </p>
      ) : (
        <ul className="flex flex-col divide-y rounded-lg border bg-card">
          {rows.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate font-medium text-sm">
                  <span className="tabular-nums">{row.number}</span> · {row.party}
                </p>
                <p className="truncate text-muted-foreground text-xs">
                  {moment(row.createdAt)} · {row.status}
                </p>
              </div>
              <span className="shrink-0 font-medium text-sm tabular-nums">{money(row.amount)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The newest orders in both directions, with their current stage. */
export function RecentFlowsCard({ report }: { report: EcosystemReport }) {
  return (
    <Card className="grid gap-6 p-5 shadow-xs lg:grid-cols-2">
      <FlowList
        title="Последние заказы магазинов"
        description="От магазинов поставщикам"
        rows={report.incoming.recent.map((row) => ({
          ...row,
          party: row.store,
          status: ORDER_STATUS_LABELS[row.status as keyof typeof ORDER_STATUS_LABELS],
        }))}
      />
      <FlowList
        title="Последние закупки магазинов"
        description="От магазинов к поставщикам платформы"
        rows={report.purchases.recent.map((row) => ({
          ...row,
          party: row.supplier,
          status: STORE_ORDER_STATUS_LABELS[row.status as keyof typeof STORE_ORDER_STATUS_LABELS],
        }))}
      />
    </Card>
  );
}
