import {
  ArrowDownRight,
  ArrowUpRight,
  Banknote,
  ReceiptText,
  ShoppingBag,
  TrendingUp,
  Users,
  XCircle,
} from "lucide-react";

import { type StatCardItem, StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

const percent = (value: number) => `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;

function change(current: number, previous: number) {
  if (previous <= 0) return null;
  return ((current - previous) / previous) * 100;
}

function deltaHint(current: number, previous: number, label: string) {
  const delta = change(current, previous);
  if (delta === null) return label;
  const Icon = delta >= 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className="inline-flex items-center gap-1">
      <Icon className={delta >= 0 ? "size-3 text-emerald-600" : "size-3 text-destructive"} />
      {percent(delta)} к прошлому периоду
    </span>
  );
}

/** Money, orders, sales and people: the dashboard's first block. */
export function FinanceKpis({ report }: { report: EcosystemReport }) {
  const { finance, previous } = report;
  const items: StatCardItem[] = [
    {
      key: "gmv",
      label: "GMV",
      value: compactMoney(finance.gmv),
      hint: deltaHint(finance.gmv, previous.gmv, "неотменённые заказы"),
      icon: ShoppingBag,
    },
    {
      key: "average-order",
      label: "Средний заказ",
      value: compactMoney(finance.averageOrder),
      hint: `${integer(finance.orders)} заказов · ${integer(finance.units)} шт.`,
      icon: ReceiptText,
    },
    {
      key: "revenue",
      label: "Выручка магазинов",
      value: compactMoney(finance.revenue),
      hint: deltaHint(finance.revenue, previous.revenue, `${integer(finance.sales)} продаж`),
      icon: Banknote,
    },
    {
      key: "profit",
      label: "Прибыль магазинов",
      value: compactMoney(finance.profit),
      hint: finance.marginPercent === null ? "—" : `маржа ${finance.marginPercent.toFixed(1)}%`,
      icon: TrendingUp,
    },
    {
      key: "sales",
      label: "Продажи",
      value: integer(finance.sales),
      hint: deltaHint(finance.sales, previous.sales, `средний чек ${compactMoney(finance.averageSale)}`),
      icon: ReceiptText,
    },
    {
      key: "cancelled",
      label: "Отмены",
      value: integer(finance.cancelled),
      hint:
        finance.cancelledShare === null
          ? "нет отмен"
          : `${finance.cancelledShare.toFixed(1)}% · ${compactMoney(finance.cancelledAmount)}`,
      icon: XCircle,
    },
    {
      key: "active",
      label: "Активные за период",
      value: integer(finance.activeSuppliers + finance.activeStores),
      hint: `${integer(finance.activeSuppliers)} поставщиков · ${integer(finance.activeStores)} магазинов`,
      icon: Users,
    },
    {
      key: "users",
      label: "Пользователи",
      value: integer(finance.usersTotal),
      hint: `${integer(finance.usersNew)} новых · ${integer(finance.usersActive)} заходили`,
      icon: Users,
    },
  ];
  return <StatCards columns={4} items={items} />;
}
