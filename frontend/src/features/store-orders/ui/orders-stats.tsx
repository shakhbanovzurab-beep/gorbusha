import { ClipboardList, Send, Truck, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney } from "@/features/store-portal/domain/format";

import { filterCount, type StoreOrder, storeOrderTotal } from "../domain/order";
import type { OrdersSummary } from "../model/orders";

/** The shop's purchasing at a glance: drafts, orders with suppliers, deliveries and the period's spend. */
export function OrdersStats({ summary, drafts }: { summary: OrdersSummary | undefined; drafts: StoreOrder[] }) {
  const count = (filter: "active" | "shipped") =>
    summary ? String(filterCount(summary.counts, drafts.length, filter)) : "—";
  const collected = drafts.reduce((sum, draft) => sum + storeOrderTotal(draft), 0);

  return (
    <StatCards
      items={[
        {
          key: "draft",
          label: "Черновики",
          value: String(drafts.length),
          hint: "собраны, но не отправлены",
          icon: ClipboardList,
        },
        { key: "active", label: "В работе", value: count("active"), hint: "у поставщиков", icon: Send },
        { key: "shipped", label: "В пути", value: count("shipped"), hint: "скоро будут у вас", icon: Truck },
        {
          key: "spend",
          label: "Сумма закупок",
          value: summary ? compactMoney(Number(summary.amount) + collected) : "—",
          hint: "без отменённых",
          icon: Wallet,
        },
      ]}
    />
  );
}
