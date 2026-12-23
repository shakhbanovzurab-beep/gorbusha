import { Inbox, PackageCheck, Truck, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";

import { filterCount } from "../model/order-filters";
import type { OrdersSummary } from "../model/orders";
import { compactMoney } from "./orders-format";

/** The whole incoming queue at a glance, counted by the server. */
export function OrdersStats({ summary }: { summary: OrdersSummary | undefined }) {
  const count = (filter: "new" | "active" | "shipped") => (summary ? String(filterCount(summary.counts, filter)) : "—");

  return (
    <StatCards
      items={[
        { key: "new", label: "Новые заказы", value: count("new"), hint: "ждут подтверждения", icon: Inbox },
        {
          key: "active",
          label: "В работе",
          value: count("active"),
          hint: "сборка и упаковка",
          icon: PackageCheck,
        },
        {
          key: "shipped",
          label: "В доставке",
          value: count("shipped"),
          hint: "переданы перевозчику",
          icon: Truck,
        },
        {
          key: "revenue",
          label: "Сумма заказов",
          value: summary ? compactMoney(Number(summary.amount)) : "—",
          hint: "без отменённых",
          icon: Wallet,
        },
      ]}
    />
  );
}
