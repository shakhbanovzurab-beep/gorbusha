import { Card } from "@/components/ui/card";
import { moment, money } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

/** The newest orders of the one funnel, with both sides' names. */
export function RecentFlowsCard({ report }: { report: EcosystemReport }) {
  return (
    <Card className="flex h-full flex-col gap-4 p-5 shadow-xs">
      <div>
        <h2 className="font-medium text-sm">Последние заказы</h2>
        <p className="text-muted-foreground text-xs">Магазин, поставщик и текущая стадия.</p>
      </div>
      {report.recent.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-6 text-center text-muted-foreground text-sm">
          За выбранный период заказов нет.
        </p>
      ) : (
        <ul className="flex flex-col divide-y rounded-lg border bg-card">
          {report.recent.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate font-medium text-sm">
                  <span className="tabular-nums">{row.number}</span> · {row.store} → {row.supplier}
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
    </Card>
  );
}
