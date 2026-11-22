import { AlertTriangle, Factory, ShoppingCart, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { DashboardReport } from "../model/report";

/** The shop's operating numbers beside the spend chart. */
export function DashboardStats({ report }: { report: DashboardReport }) {
  return (
    <StatCards
      items={[
        {
          key: "active",
          label: "Активные заказы",
          value: integer(report.activeOrders),
          hint: "у поставщиков",
          icon: ShoppingCart,
        },
        {
          key: "suppliers",
          label: "Поставщики",
          value: integer(report.suppliers),
          hint: "предлагают товары",
          icon: Factory,
        },
        {
          key: "average",
          label: "Средний заказ",
          value: compactMoney(report.averageOrder),
          hint: "по всем поставщикам",
          icon: Wallet,
        },
        {
          key: "out",
          label: "Нет в наличии",
          value: integer(report.outOfStock),
          hint: "позиций каталога",
          icon: AlertTriangle,
        },
      ]}
    />
  );
}
