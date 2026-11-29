"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import { applyDashboardAction, type DashboardWidgets, loadWidgets, saveWidgets } from "../model/dashboard-widgets";
import type { RevenuePeriod } from "../model/revenue";
import { useSupplierDashboard } from "../model/supplier-dashboard";
import { DashboardData } from "./dashboard-data";
import { RevenuePeriodTabs } from "./revenue-period";
import { onAgentClientAction } from "@/lib/agent-client-actions";

import { WidgetSettings } from "./widget-settings";

const PAGE =
  "flex min-h-[calc(100dvh-3rem)] w-full flex-col gap-4 p-4 pb-20 md:p-6 md:pb-24 lg:h-[calc(100dvh-3rem)] lg:overflow-y-auto";

/** The supplier dashboard: the period at the top, every widget below follows it. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<RevenuePeriod>("month");
  const [widgets, setWidgets] = useState<DashboardWidgets>(() => loadWidgets());
  const dashboard = useSupplierDashboard(period);

  useEffect(
    () =>
      onAgentClientAction((action) => {
        if (action.dashboard) setWidgets(applyDashboardAction(action.dashboard));
      }),
    [],
  );

  const updateWidgets = (next: DashboardWidgets) => {
    setWidgets(next);
    saveWidgets(next);
  };

  if (dashboard.isPending) {
    return (
      <div className={PAGE}>
        <h1 className="sr-only">Дашборд</h1>
        <Card className="h-[28rem] animate-pulse bg-muted/30" aria-hidden="true" />
      </div>
    );
  }

  if (dashboard.isError) {
    return (
      <div className={PAGE}>
        <h1 className="sr-only">Дашборд</h1>
        <Card className="flex flex-col items-start gap-3 p-5">
          <p className="font-medium text-sm">Дашборд не загрузился</p>
          <p className="text-muted-foreground text-sm">Проверьте соединение и повторите запрос.</p>
          <Button type="button" variant="outline" onClick={() => void dashboard.refetch()}>
            Повторить
          </Button>
        </Card>
      </div>
    );
  }

  return (
    <div className={PAGE}>
      <h1 className="sr-only">Дашборд</h1>
      <DashboardData
        data={dashboard.data}
        period={period}
        widgets={widgets}
        controls={
          <div className="flex flex-wrap items-center gap-2">
            <RevenuePeriodTabs value={period} onChange={setPeriod} />
            <WidgetSettings widgets={widgets} onChange={updateWidgets} />
          </div>
        }
      />
    </div>
  );
}
