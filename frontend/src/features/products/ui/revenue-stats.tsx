import { Boxes, ShoppingBag, TrendingUp, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";

import type { SupplierDashboard } from "../model/supplier-dashboard";
import { money } from "./format";

/** The supplier's operating numbers beside the revenue chart. */
export function RevenueStats({ data }: { data: SupplierDashboard }) {
  return (
    <StatCards
      size="compact"
      items={[
        {
          key: "average",
          label: "Средняя в день",
          value: money(data.averagePerDay),
          hint: "за выбранный период",
          icon: TrendingUp,
        },
        {
          key: "orders",
          label: "Заказы",
          value: Intl.NumberFormat("ru-RU").format(data.orders),
          hint: "без отменённых",
          icon: ShoppingBag,
        },
        {
          key: "average-order",
          label: "Средний заказ",
          value: money(data.averageOrder),
          hint: "по всем магазинам",
          icon: Wallet,
        },
        {
          key: "catalogue",
          label: "Каталог",
          value: Intl.NumberFormat("ru-RU").format(data.catalogue.products),
          hint: data.catalogue.outOfStock > 0 ? `${data.catalogue.outOfStock} без остатка` : "всё в наличии",
          icon: Boxes,
        },
      ]}
    />
  );
}
