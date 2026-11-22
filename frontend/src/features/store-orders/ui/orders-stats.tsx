import { ClipboardList, Send, Truck, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney } from "@/features/store-portal/domain/format";

import { type StoreOrder, storeOrderStats, storeOrderTotal } from "../domain/order";

/** The shop's purchasing at a glance: drafts, orders with suppliers, deliveries and the period's spend. */
export function OrdersStats({ orders }: { orders: StoreOrder[] }) {
  const stats = storeOrderStats(orders);
  const spend = orders
    .filter((order) => order.status !== "cancelled")
    .reduce((sum, order) => sum + storeOrderTotal(order), 0);

  return (
    <StatCards
      items={[
        {
          key: "draft",
          label: "Черновики",
          value: String(stats.draft),
          hint: "собраны, но не отправлены",
          icon: ClipboardList,
        },
        { key: "active", label: "В работе", value: String(stats.active), hint: "у поставщиков", icon: Send },
        { key: "shipped", label: "В пути", value: String(stats.shipped), hint: "скоро будут у вас", icon: Truck },
        { key: "spend", label: "Сумма закупок", value: compactMoney(spend), hint: "без отменённых", icon: Wallet },
      ]}
    />
  );
}
