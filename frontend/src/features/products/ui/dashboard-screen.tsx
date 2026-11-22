"use client";

import { useMemo, useState } from "react";

import { type DashboardWidgets, loadWidgets, saveWidgets } from "../model/dashboard-widgets";
import { EMPTY_REVENUE_FILTERS, type RevenueFilters, type RevenuePeriod, revenueReport } from "../model/revenue";
import { RevenueBreakdown } from "./revenue-breakdown";
import { RevenueCard } from "./revenue-card";
import { RevenueFiltersButton } from "./revenue-filters";
import { RevenuePeriodTabs } from "./revenue-period";
import { RevenueStats } from "./revenue-stats";
import { WidgetSettings } from "./widget-settings";

/** The revenue dashboard: period and filters at the top, every widget below follows them. */
export function DashboardScreen() {
  const [period, setPeriod] = useState<RevenuePeriod>("month");
  const [filters, setFilters] = useState<RevenueFilters>(EMPTY_REVENUE_FILTERS);
  const [widgets, setWidgets] = useState<DashboardWidgets>(() => loadWidgets());
  const [now] = useState(() => new Date());

  const report = useMemo(() => revenueReport(period, filters, now), [period, filters, now]);

  const updateWidgets = (next: DashboardWidgets) => {
    setWidgets(next);
    saveWidgets(next);
  };

  const controls = (
    <div className="flex flex-wrap items-center gap-2">
      <RevenuePeriodTabs value={period} onChange={setPeriod} />
      <RevenueFiltersButton filters={filters} onChange={setFilters} />
      <WidgetSettings widgets={widgets} onChange={updateWidgets} />
    </div>
  );

  return (
    <div
      data-content-padding="false"
      className="flex min-h-[calc(100dvh-3rem)] w-full flex-col gap-4 p-4 pb-20 md:p-6 md:pb-24 lg:h-[calc(100dvh-3rem)] lg:overflow-y-auto"
    >
      <h1 className="sr-only">Дашборд</h1>

      <RevenueCard period={period} report={report} controls={controls} className="lg:min-h-0 lg:flex-1" />
      {widgets.kpis ? <RevenueStats report={report} period={period} filters={filters} now={now} /> : null}

      {widgets.employees || widgets.departments || widgets.directions ? (
        <div className="grid gap-4 md:grid-cols-2 lg:min-h-0 lg:flex-1 xl:grid-cols-3">
          {widgets.employees ? (
            <RevenueBreakdown title="По сотрудникам" dimension="employee" period={period} filters={filters} now={now} />
          ) : null}
          {widgets.departments ? (
            <RevenueBreakdown title="По отделам" dimension="department" period={period} filters={filters} now={now} />
          ) : null}
          {widgets.directions ? (
            <RevenueBreakdown
              title="По направлениям"
              dimension="direction"
              period={period}
              filters={filters}
              now={now}
            />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
