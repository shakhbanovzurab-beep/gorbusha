import { CircleCheck, Hourglass, Store, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";

import type { Store as StoreModel } from "../domain/store";
import { storeTotals } from "../model/filters";
import { compactMoney, integer } from "./format";

/** The platform's client base at a glance: how many shops, how many active, and their monthly turnover. */
export function StoresStats({ stores }: { stores: StoreModel[] }) {
  const totals = storeTotals(stores);

  return (
    <StatCards
      items={[
        {
          key: "total",
          label: "Магазины на платформе",
          value: integer(totals.total),
          hint: "наши клиенты",
          icon: Store,
        },
        {
          key: "active",
          label: "Активные",
          value: integer(totals.active),
          hint: `${totals.total > 0 ? Math.round((totals.active / totals.total) * 100) : 0}% клиентов`,
          icon: CircleCheck,
        },
        {
          key: "pending",
          label: "На модерации",
          value: integer(totals.pending),
          hint: "ждут проверки",
          icon: Hourglass,
        },
        {
          key: "revenue",
          label: "Оборот за месяц",
          value: compactMoney(totals.revenue),
          hint: "суммарно по клиентам",
          icon: Wallet,
        },
      ]}
    />
  );
}
