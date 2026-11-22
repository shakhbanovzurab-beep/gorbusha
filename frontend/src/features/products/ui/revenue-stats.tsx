import { Compass, TrendingUp, Trophy, Users } from "lucide-react";

import { StatCards } from "@/components/stat-cards";

import { type RevenueFilters, type RevenuePeriod, type RevenueReport, revenueStructure } from "../model/revenue";
import { money } from "./format";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const compact = (value: number) => `${COMPACT.format(value)} ₽`;

const DAYS: Record<RevenuePeriod, number> = { day: 1, week: 7, month: 30, year: 365 };

/** The revenue KPIs: average, best direction, top person and the size of the filtered team. */
export function RevenueStats({
  report,
  period,
  filters,
  now,
}: {
  report: RevenueReport;
  period: RevenuePeriod;
  filters: RevenueFilters;
  now: Date;
}) {
  const employees = revenueStructure(period, filters, "employee", now);
  const directions = revenueStructure(period, filters, "direction", now);
  const average = report.total / DAYS[period];
  const topDirection = directions[0];
  const topEmployee = employees[0];

  return (
    <StatCards
      size="compact"
      items={[
        { key: "average", label: "Средняя в день", value: money(Math.round(average)), icon: TrendingUp },
        {
          key: "direction",
          label: "Лучшее направление",
          value: topDirection?.label ?? "—",
          hint: topDirection ? compact(topDirection.amount) : undefined,
          icon: Compass,
        },
        {
          key: "employee",
          label: "Лидер продаж",
          value: topEmployee?.label ?? "—",
          hint: topEmployee ? compact(topEmployee.amount) : undefined,
          icon: Trophy,
        },
        {
          key: "team",
          label: "Сотрудников в выборке",
          value: String(employees.length),
          icon: Users,
        },
      ]}
    />
  );
}
