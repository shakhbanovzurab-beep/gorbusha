"use client";

import { type ReactNode, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { onAgentClientAction } from "@/lib/agent-client-actions";

import { type StorePeriod, useStoreDashboard } from "../model/report";
import { applyStoreDashboardAction, loadStoreWidgets, type StoreWidgets, saveStoreWidgets } from "../model/widgets";
import { AttentionCard } from "./attention-card";
import { CategoryCard } from "./category-card";
import { DashboardStats } from "./dashboard-stats";
import { StorePeriodTabs } from "./period-tabs";
import { RecentOrders } from "./recent-orders";
import { SpendCard } from "./spend-card";
import { TopSuppliers } from "./top-suppliers";
import { StoreWidgetSettings } from "./widget-settings";

/** The shop's dashboard: purchasing volume, orders with suppliers and what needs attention today. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<StorePeriod>("90");
  const [widgets, setWidgets] = useState<StoreWidgets>(() => loadStoreWidgets());
  const dashboard = useStoreDashboard(period);

  const updateWidgets = (next: StoreWidgets) => {
    setWidgets(next);
    saveStoreWidgets(next);
  };

  useEffect(
    () =>
      onAgentClientAction((action) => {
        if (action.dashboard) setWidgets(applyStoreDashboardAction(action.dashboard));
      }),
    [],
  );

  if (dashboard.isPending) {
    return (
      <Page toolbar={<Toolbar period={period} onPeriod={setPeriod} widgets={widgets} onWidgets={updateWidgets} />}>
        <Card className="h-96 animate-pulse bg-muted/30" aria-hidden="true" />
      </Page>
    );
  }

  if (dashboard.isError) {
    return (
      <Page toolbar={<Toolbar period={period} onPeriod={setPeriod} widgets={widgets} onWidgets={updateWidgets} />}>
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
    <Page toolbar={<Toolbar period={period} onPeriod={setPeriod} widgets={widgets} onWidgets={updateWidgets} />}>
      {widgets.spend ? <SpendCard report={dashboard.data} /> : null}
      {widgets.stats ? <DashboardStats report={dashboard.data} /> : null}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {widgets.top_suppliers ? <TopSuppliers report={dashboard.data} /> : null}
        {widgets.store_categories ? <CategoryCard report={dashboard.data} /> : null}
        {widgets.attention ? <AttentionCard report={dashboard.data} /> : null}
        {widgets.recent ? (
          <div className="md:col-span-2">
            <RecentOrders report={dashboard.data} />
          </div>
        ) : null}
      </div>
    </Page>
  );
}

function Page({ toolbar, children }: { toolbar: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 p-4 md:p-6">
      <h1 className="sr-only">Дашборд</h1>
      {toolbar}
      {children}
    </div>
  );
}

function Toolbar({
  period,
  onPeriod,
  widgets,
  onWidgets,
}: {
  period: StorePeriod;
  onPeriod: (period: StorePeriod) => void;
  widgets: StoreWidgets;
  onWidgets: (widgets: StoreWidgets) => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      <StorePeriodTabs value={period} onChange={onPeriod} />
      <StoreWidgetSettings widgets={widgets} onChange={onWidgets} />
    </div>
  );
}
