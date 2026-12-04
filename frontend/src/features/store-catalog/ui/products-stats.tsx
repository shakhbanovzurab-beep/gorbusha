import { Boxes, CircleCheck, Factory, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import { type StoreProductRow, storeProductTotals } from "../model/products";

/** The market at a glance: how many goods, from how many suppliers, and at what price. */
export function ProductsStats({ rows }: { rows: StoreProductRow[] }) {
  const totals = storeProductTotals(rows);

  return (
    <StatCards
      items={[
        {
          key: "total",
          label: "Позиций в каталоге",
          value: integer(totals.total),
          hint: "предложений по странам",
          icon: Boxes,
        },
        {
          key: "suppliers",
          label: "Поставщиков",
          value: integer(totals.suppliers),
          hint: "предлагают эти товары",
          icon: Factory,
        },
        {
          key: "average",
          label: "Средняя цена",
          value: compactMoney(Math.round(totals.average)),
          hint: "по лучшему предложению",
          icon: Wallet,
        },
        {
          key: "stock",
          label: "В наличии",
          value: integer(totals.inStock),
          hint: "позиций можно заказать",
          icon: CircleCheck,
        },
      ]}
    />
  );
}
