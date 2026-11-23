"use client";

import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import { type StorePeriod, useStoreDashboard } from "../model/report";
import { AttentionCard } from "./attention-card";
import { CategoryCard } from "./category-card";
import { DashboardStats } from "./dashboard-stats";
import { StorePeriodTabs } from "./period-tabs";
import { RecentOrders } from "./recent-orders";
import { SpendCard } from "./spend-card";
import { TopSuppliers } from "./top-suppliers";

/** The shop's dashboard: purchasing volume, orders with suppliers and what needs attention today. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<StorePeriod>("90");
  const dashboard = useStoreDashboard(period);
  const tabs = <StorePeriodTabs value={period} onChange={setPeriod} />;

  if (dashboard.isPending) {
    return (
      <Page tabs={tabs}>
        <Card className="h-96 animate-pulse bg-muted/30" aria-hidden="true" />
      </Page>
    );
  }

  if (dashboard.isError) {
    return (
      <Page tabs={tabs}>
        <Card className="flex flex-col items-start gap-3 p-5">
          <p className="font-medium text-sm">Дашборд не загрузился</p>
          <p className="text-muted-foreground text-sm">Проверьте соединение и повторите запрос.</p>
          <Button type="button" variant="outline" onClick={() => void dashboard.refetch()}>
            Повторить
          </Button>
        </Card>
      </Page>
    );
  }

  return (
    <Page tabs={tabs}>
      <SpendCard report={dashboard.data} />
      <DashboardStats report={dashboard.data} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <TopSuppliers report={dashboard.data} />
        <CategoryCard report={dashboard.data} />
        <AttentionCard report={dashboard.data} />
        <div className="md:col-span-2">
          <RecentOrders report={dashboard.data} />
        </div>
      </div>
    </Page>
  );
}

function Page({ tabs, children }: { tabs: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-semibold text-xl tracking-tight">Дашборд магазина</h1>
          <p className="text-muted-foreground text-sm">Закупки у поставщиков, заказы и состояние каталога.</p>
        </div>
        {tabs}
      </div>
      {children}
    </div>
  );
}
