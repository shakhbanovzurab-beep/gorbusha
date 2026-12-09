"use client";

import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import { useEcosystemReport } from "../model/ecosystem";
import type { DashboardPeriod } from "../model/ecosystem-types";
import { AttentionCard } from "./attention-card";
import { CatalogCard } from "./catalog-card";
import { EcosystemKpis } from "./ecosystem-kpis";
import { FinanceKpis } from "./finance-kpis";
import { LeoStorageCards } from "./leo-storage-cards";
import { OrderStatusCard } from "./order-status-card";
import { PeriodTabs } from "./period-tabs";
import { RecentFlowsCard } from "./recent-flows-card";
import { StoreTable } from "./store-table";
import { SupplierTable } from "./supplier-table";
import { TopStoresCard } from "./top-stores-card";
import { TopSuppliersCard } from "./top-suppliers-card";

/** The operator's dashboard: both bases, one order funnel, the catalogue and the signals to act on. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<DashboardPeriod>("30d");
  const report = useEcosystemReport(period);
  const tabs = <PeriodTabs value={period} onChange={setPeriod} />;

  if (report.isPending) {
    return (
      <Page tabs={tabs}>
        <Card className="h-96 animate-pulse bg-muted/30" aria-hidden="true" />
      </Page>
    );
  }

  if (report.isError) {
    return (
      <Page tabs={tabs}>
        <Card className="flex flex-col items-start gap-3 p-5">
          <p className="font-medium text-sm">Дашборд не загрузился</p>
          <p className="text-muted-foreground text-sm">Проверьте соединение и повторите запрос.</p>
          <Button type="button" variant="outline" onClick={() => void report.refetch()}>
            Повторить
          </Button>
        </Card>
      </Page>
    );
  }

  return (
    <Page tabs={tabs}>
      <EcosystemKpis report={report.data} />
      <FinanceKpis report={report.data} />
      <LeoStorageCards report={report.data} />
      <OrderStatusCard rows={report.data.orders.statuses} />
      <div className="grid gap-4 lg:grid-cols-3">
        <TopStoresCard report={report.data} />
        <TopSuppliersCard report={report.data} />
        <CatalogCard report={report.data} />
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <AttentionCard report={report.data} />
        <div className="min-w-0 xl:col-span-2">
          <RecentFlowsCard report={report.data} />
        </div>
      </div>
      <SupplierTable rows={report.data.supplierRows} />
      <StoreTable rows={report.data.storeRows} />
    </Page>
  );
}

function Page({ tabs, children }: { tabs: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl tracking-tight">Дашборд</h1>
        {tabs}
      </header>
      {children}
    </div>
  );
}
