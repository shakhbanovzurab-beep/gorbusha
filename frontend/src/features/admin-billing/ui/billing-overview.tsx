"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { usePollingResource } from "@/hooks/use-polling-resource";
import { lazyComponent } from "@/lib/lazy-component";

import { overviewResource } from "../model/billing-store";
import { BillingState } from "./billing-state";
import { KpiCards, KpiCardsSkeleton } from "./kpi-cards";
import { PaymentStatusCard } from "./payment-status-card";
import { PayoutsCard } from "./payouts-card";

// Recharts is heavy; load it after the KPIs, behind a placeholder of the same size.
const RevenueChart = lazyComponent(() => import("./revenue-chart").then((module) => module.RevenueChart), {
  loading: () => <Skeleton className="h-96 rounded-xl" />,
});

const retry = () => void overviewResource.refresh();

const overviewSkeleton = (
  <div className="flex flex-col gap-4" aria-busy="true">
    <span className="sr-only">Загружаем показатели…</span>
    <KpiCardsSkeleton />
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Skeleton className="h-96 rounded-xl xl:col-span-8" />
      <Skeleton className="h-96 rounded-xl xl:col-span-4" />
    </div>
  </div>
);

/** Ruble KPIs, the revenue chart, payment statuses and payouts from GET /api/admin/billing/overview. */
export function BillingOverview() {
  const state = usePollingResource(overviewResource);

  return (
    <BillingState
      state={state}
      fallback={overviewSkeleton}
      errorTitle="Не удалось загрузить показатели"
      onRetry={retry}
    >
      {(overview) => {
        // The platform accounts in rubles only; the demo keeps one money section.
        const selected = overview.by_currency.find((entry) => entry.currency === "RUB");
        if (!selected) return null;
        return (
          <div className="flex flex-col gap-4">
            <KpiCards currency={selected.currency} kpis={selected.kpis} totals={overview.totals} />
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div className="xl:col-span-8">
                <RevenueChart currency={selected.currency} months={selected.revenue_by_month} />
              </div>
              <div className="flex flex-col gap-4 xl:col-span-4">
                <PaymentStatusCard currency={selected.currency} summary={selected.payments_by_status} />
                <PayoutsCard currency={selected.currency} payouts={selected.payouts} />
              </div>
            </div>
          </div>
        );
      }}
    </BillingState>
  );
}
