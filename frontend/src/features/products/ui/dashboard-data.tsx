"use client";

import type { ReactNode } from "react";

import type { DashboardWidgets } from "../model/dashboard-widgets";
import type { RevenuePeriod } from "../model/revenue";
import type { SupplierDashboard } from "../model/supplier-dashboard";
import { RevenueBreakdown } from "./revenue-breakdown";
import { RevenueCard } from "./revenue-card";
import { RevenueStats } from "./revenue-stats";

/** The loaded dashboard: the revenue card, the KPIs and the three ranked lists. */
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
      <RevenueCard period={period} report={data.report} controls={controls} className="lg:min-h-0 lg:flex-1" />
      {widgets.kpis ? <RevenueStats data={data} /> : null}
      <div className="grid gap-4 md:grid-cols-2 lg:min-h-0 lg:flex-1 xl:grid-cols-3">
        {widgets.stores ? (
          <RevenueBreakdown title="Топ магазинов" rows={data.topStores} empty="Заказов в этом периоде ещё нет." />
        ) : null}
        {widgets.categories ? (
          <RevenueBreakdown
            title="По категориям"
            rows={data.topCategories}
            empty="Нет проданных категорий за период."
          />
        ) : null}
        {widgets.products ? (
          <RevenueBreakdown title="Топ товаров" rows={data.topProducts} empty="Нет проданных товаров за период." />
        ) : null}
      </div>
    </>
  );
}
