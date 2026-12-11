"use client";

import { Badge } from "@/components/ui/badge";
import { date, integer, money } from "@/features/store-portal/domain/format";

import type { SupplierRow } from "../model/ecosystem-types";
import { DashboardTable } from "./dashboard-table";

const percent = (value: number | null) => (value === null ? "—" : `${value.toFixed(1)}%`);

/** Every supplier with the period's orders, money, catalogue and last activity. */
export function SupplierTable({ rows }: { rows: SupplierRow[] }) {
  return (
    <DashboardTable
      title="Поставщики"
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
      csvName="suppliers.csv"
      empty="Поставщиков нет"
      columns={[
        {
          key: "name",
          label: "Поставщик",
          value: (row) => row.name,
          render: (row) => (
            <div className="flex flex-col gap-0.5">
              <span className="flex items-center gap-1.5 font-medium">
                {row.name}
                {row.verified ? <Badge variant="secondary">Проверен</Badge> : null}
              </span>
              <span className="text-muted-foreground text-xs">
                {row.city || "—"} · рейтинг {row.rating.toFixed(1)}
              </span>
            </div>
          ),
        },
        { key: "orders", label: "Заказы", value: (row) => row.orders, align: "right" },
        { key: "units", label: "Единицы", value: (row) => row.units, align: "right" },
        { key: "gmv", label: "GMV", value: (row) => row.gmv, align: "right", render: (row) => money(row.gmv) },
        {
          key: "average",
          label: "Средний заказ",
          value: (row) => (row.orders ? row.gmv / row.orders : 0),
          align: "right",
          render: (row) => money(row.orders ? row.gmv / row.orders : 0),
        },
        {
          key: "margin",
          label: "Маржа",
          value: (row) => row.margin,
          align: "right",
          render: (row) => money(row.margin),
        },
        {
          key: "marginPercent",
          label: "Маржинальность",
          value: (row) => row.marginPercent,
          align: "right",
          render: (row) => percent(row.marginPercent),
        },
        { key: "stores", label: "Магазины", value: (row) => row.stores, align: "right" },
        {
          key: "products",
          label: "Каталог",
          value: (row) => row.products,
          align: "right",
          render: (row) => (
            <span>
              {integer(row.products)} / {integer(row.inStock)}
              <span className="text-muted-foreground text-xs"> в наличии</span>
            </span>
          ),
        },
        {
          key: "cancelled",
          label: "Отмены",
          value: (row) => row.cancelled,
          align: "right",
          render: (row) => (row.cancelled ? `${integer(row.cancelled)} · ${money(row.cancelledAmount)}` : "—"),
        },
        {
          key: "lastOrder",
          label: "Последний заказ",
          value: (row) => row.lastOrder,
          render: (row) => (row.lastOrder ? date(row.lastOrder) : "—"),
        },
        {
          key: "lastImport",
          label: "Последний импорт",
          value: (row) => row.lastImport,
          render: (row) => (row.lastImport ? date(row.lastImport) : "—"),
        },
      ]}
    />
  );
}
