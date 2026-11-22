import { Inbox, PackageCheck, Truck, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";

import { type Order, orderTotal } from "../domain/orders";
import { orderStats } from "../model/order-filters";
import { compactMoney } from "./orders-format";

/** The incoming order queue at a glance. */
export function OrdersStats({ orders }: { orders: Order[] }) {
  const stats = orderStats(orders);
  const revenue = orders
    .filter((order) => order.status !== "cancelled")
    .reduce((sum, order) => sum + orderTotal(order), 0);

  return (
    <StatCards
      items={[
        { key: "new", label: "Новые заказы", value: String(stats.new), hint: "ждут подтверждения", icon: Inbox },
        {
          key: "active",
          label: "В работе",
          value: String(stats.active),
          hint: "сборка и упаковка",
          icon: PackageCheck,
        },
        {
          key: "shipped",
          label: "В доставке",
          value: String(stats.shipped),
          hint: "переданы перевозчику",
          icon: Truck,
        },
        {
          key: "revenue",
          label: "Сумма заказов",
          value: compactMoney(revenue),
          hint: "без отменённых",
          icon: Wallet,
        },
      ]}
    />
  );
}
