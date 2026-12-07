"use client";

import type { ReactNode } from "react";

import type { DashboardWidgets } from "../model/dashboard-widgets";
import type { RevenuePeriod } from "../model/revenue";
import type { SupplierDashboard } from "../model/supplier-dashboard";
import { DashboardBreakdowns } from "./dashboard-breakdowns";
import { DashboardKpis } from "./dashboard-kpis";
import { RevenueCard } from "./revenue-card";

/** The loaded dashboard: the chart, the six numbers and the three breakdowns. */
export function DashboardData({
  data,
  period,
  widgets,
  controls,
}: {
  data: SupplierDashboard;
  period: RevenuePeriod;
  widgets: DashboardWidgets;
  controls: ReactNode;
}) {
  return (
    <>
      <RevenueCard period={period} report={data.report} controls={controls} className="lg:min-h-0" />
      {widgets.kpis ? <DashboardKpis data={data} /> : null}
      <DashboardBreakdowns data={data} />
    </>
  );
}
