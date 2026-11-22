"use client";

import { useMemo, useState } from "react";

import { ecosystemReport } from "../model/ecosystem";
import type { DashboardPeriod } from "../model/ecosystem-types";
import { AttentionCard } from "./attention-card";
import { CatalogCard } from "./catalog-card";
import { EcosystemKpis } from "./ecosystem-kpis";
import { OrderStatusCard } from "./order-status-card";
import { PeriodTabs } from "./period-tabs";
import { RecentFlowsCard } from "./recent-flows-card";
import { TopStoresCard } from "./top-stores-card";
import { TopSuppliersCard } from "./top-suppliers-card";

/** The platform operator's dashboard: both bases, both order flows, the catalogue and the signals to act on. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<DashboardPeriod>("30d");
  const report = useMemo(() => ecosystemReport(period), [period]);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-3xl tracking-tight">Дашборд</h1>
          <p className="text-muted-foreground text-sm">
            Поставщики, магазины, заказы и каталог платформы в одном окне.
          </p>
        </div>
        <PeriodTabs value={period} onChange={setPeriod} />
      </header>

      <EcosystemKpis report={report} />

      <div className="grid gap-4 lg:grid-cols-2">
        <OrderStatusCard
          title="Заказы магазинов"
          description="От магазинов поставщикам: очередь и стадии."
          rows={report.incoming.statuses}
        />
        <OrderStatusCard
          title="Закупки магазинов"
          description="Покупки магазинов у поставщиков платформы."
          rows={report.purchases.statuses}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <TopStoresCard report={report} />
        <TopSuppliersCard report={report} />
        <CatalogCard report={report} />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <AttentionCard report={report} />
        <div className="min-w-0 xl:col-span-2">
          <RecentFlowsCard report={report} />
        </div>
      </div>
    </div>
  );
}
