"use client";

import { type ReactNode, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { onAgentClientAction } from "@/lib/agent-client-actions";

import { type StorePeriod, useStoreDashboard } from "../model/report";
import { applyStoreDashboardAction, loadStoreWidgets, type StoreWidgets, saveStoreWidgets } from "../model/widgets";
import { StoreDashboardBreakdowns } from "./dashboard-breakdowns";
import { StoreDashboardKpis } from "./dashboard-kpis";
import { StorePeriodTabs } from "./period-tabs";
import { StoreRevenueProfitCard } from "./revenue-profit-card";
import { StoreWidgetSettings } from "./widget-settings";

const PAGE = "flex min-h-[calc(100dvh-3rem)] w-full flex-col gap-4 p-4 pb-20 md:p-6 md:pb-24";

/** The shop's dashboard: revenue and profit, its operating numbers and three breakdowns. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<StorePeriod>("30");
  const [widgets, setWidgets] = useState<StoreWidgets>(() => loadStoreWidgets());
  const dashboard = useStoreDashboard(period);

  const updateWidgets = (next: StoreWidgets) => {
    setWidgets(next);
    saveStoreWidgets(next);
  };
  const toolbar = <Toolbar period={period} onPeriod={setPeriod} widgets={widgets} onWidgets={updateWidgets} />;

  useEffect(
    () =>
      onAgentClientAction((action) => {
        if (action.dashboard) setWidgets(applyStoreDashboardAction(action.dashboard));
      }),
    [],
  );

  if (dashboard.isPending) {
    return (
      <Page toolbar={toolbar}>
        <Card className="h-96 animate-pulse bg-muted/30" aria-hidden="true" />
      </Page>
    );
  }

  if (dashboard.isError) {
    return (
      <Page toolbar={toolbar}>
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
    <Page>
      {widgets.chart ? (
        <StoreRevenueProfitCard report={dashboard.data} controls={toolbar} />
      ) : (
        <div className="flex justify-end">{toolbar}</div>
      )}
      {widgets.kpis ? <StoreDashboardKpis report={dashboard.data} /> : null}
      <StoreDashboardBreakdowns report={dashboard.data} widgets={widgets} />
    </Page>
  );
}

function Page({ toolbar, children }: { toolbar?: ReactNode; children: ReactNode }) {
  return (
    <div className={PAGE}>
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
