"use client";

import type { ReactNode } from "react";

import type { DashboardWidgets } from "../model/dashboard-widgets";
import type { RevenuePeriod } from "../model/revenue";
import type { SupplierDashboard } from "../model/supplier-dashboard";
import { DashboardKpis } from "./dashboard-kpis";
import { RevenueCard } from "./revenue-card";

/** The loaded dashboard: the revenue chart and the six operating numbers. */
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
    </>
  );
}
