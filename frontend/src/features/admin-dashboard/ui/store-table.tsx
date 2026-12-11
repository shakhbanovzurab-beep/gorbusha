"use client";

import { date, integer, money } from "@/features/store-portal/domain/format";

import type { StoreRow } from "../model/ecosystem-types";
import { DashboardTable } from "./dashboard-table";

const percent = (value: number | null) => (value === null ? "—" : `${value.toFixed(1)}%`);

/** Every store with purchases, sales, profit and the period's activity. */
export function StoreTable({ rows }: { rows: StoreRow[] }) {
  return (
    <DashboardTable
      title="Магазины"
      rows={rows}
      rowKey={(row) => row.id}
      searchText={(row) => `${row.name} ${row.city}`}
      status={(row) => row.status}
      statusOptions={[
        { value: "all", label: "Все статусы" },
        { value: "active", label: "Активные" },
        { value: "paused", label: "На паузе" },
        { value: "pending", label: "На модерации" },
      ]}
      csvName="stores.csv"
      empty="Магазинов нет"
      columns={[
        {
          key: "name",
          label: "Магазин",
          value: (row) => row.name,
          render: (row) => (
            <div className="flex flex-col gap-0.5">
              <span className="font-medium">{row.name}</span>
              <span className="text-muted-foreground text-xs">{row.city || "—"}</span>
            </div>
          ),
        },
        { key: "orders", label: "Заказы", value: (row) => row.orders, align: "right" },
        {
          key: "purchases",
          label: "Закупки",
          value: (row) => row.purchases,
          align: "right",
          render: (row) => money(row.purchases),
        },
        {
          key: "averageOrder",
          label: "Средний заказ",
          value: (row) => row.averageOrder,
          align: "right",
          render: (row) => money(row.averageOrder),
        },
        { key: "units", label: "Единицы", value: (row) => row.units, align: "right" },
        {
          key: "revenue",
          label: "Продажи",
          value: (row) => row.revenue,
          align: "right",
          render: (row) => money(row.revenue),
        },
        {
          key: "profit",
          label: "Прибыль",
          value: (row) => row.profit,
          align: "right",
          render: (row) => money(row.profit),
        },
        {
          key: "marginPercent",
          label: "Маржинальность",
          value: (row) => row.marginPercent,
          align: "right",
          render: (row) => percent(row.marginPercent),
        },
        {
          key: "sales",
          label: "Продаж",
          value: (row) => row.sales,
          align: "right",
          render: (row) => integer(row.sales),
        },
        {
          key: "averageSale",
          label: "Средний чек",
          value: (row) => row.averageSale,
          align: "right",
          render: (row) => money(row.averageSale),
        },
        {
          key: "activeProducts",
          label: "Активные товары",
          value: (row) => row.activeProducts,
          align: "right",
          render: (row) => integer(row.activeProducts),
        },
        {
          key: "refunds",
          label: "Возвраты",
          value: (row) => row.refunds,
          align: "right",
          render: (row) => (row.refunds ? `${integer(row.refunds)} · ${money(row.refundAmount)}` : "—"),
        },
        {
          key: "lastSale",
          label: "Последняя продажа",
          value: (row) => row.lastSale,
          render: (row) => (row.lastSale ? date(row.lastSale) : "—"),
        },
      ]}
    />
  );
}
