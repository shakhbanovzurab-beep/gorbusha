import { Receipt, Send, TrendingUp, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer, money } from "@/features/store-portal/domain/format";

import { type StoreSale, saleTotals } from "../domain/sale";

/** Деньги магазина по выбранному периоду: выручка, средний чек, маржа и доля Telegram. */
export function SalesStats({ sales }: { sales: StoreSale[] }) {
  const totals = saleTotals(sales);

  return (
    <StatCards
      items={[
        {
          key: "revenue",
          label: "Выручка",
          value: compactMoney(totals.revenue),
          hint: `${integer(totals.paidCount)} оплаченных продаж`,
          icon: Wallet,
        },
        {
          key: "average",
          label: "Средний чек",
          value: money(Math.round(totals.average)),
          hint: totals.pendingCount > 0 ? `${integer(totals.pendingCount)} ждут оплаты` : "все продажи оплачены",
          icon: Receipt,
        },
        {
          key: "margin",
          label: "Маржа",
          value: compactMoney(totals.margin),
          hint: "выручка минус закупка",
          icon: TrendingUp,
        },
        {
          key: "telegram",
          label: "Продажи из Telegram",
          value: `${Math.round(totals.telegramShare * 100)}%`,
          hint: `${integer(totals.telegramCount)} продаж · ${compactMoney(totals.telegramRevenue)}`,
          icon: Send,
        },
      ]}
    />
  );
}
