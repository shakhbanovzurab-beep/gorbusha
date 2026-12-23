import { Boxes, PackageCheck, Wallet } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { ProductPage } from "../model/products";

/** «Мои товары» в цифрах: позиции, остаток и стоимость склада. */
export function ProductsStats({ totals }: { totals: ProductPage["totals"] }) {
  return (
    <StatCards
      items={[
        {
          key: "positions",
          label: "Позиций",
          value: integer(totals.count),
          hint: totals.supplyUnits > 0 ? "свои и от поставщиков" : "закупки и ручные товары",
          icon: Boxes,
        },
        {
          key: "units",
          label: "Остаток",
          value: integer(totals.units),
          hint: totals.supplyUnits > 0 ? `своих, ещё ${integer(totals.supplyUnits)} у поставщиков` : "единиц на складе",
          icon: PackageCheck,
        },
        {
          key: "purchase",
          label: "Стоимость закупки",
          value: compactMoney(totals.purchaseValue),
          hint: "по последней цене закупки",
          icon: Wallet,
        },
        {
          key: "retail",
          label: "Стоимость витрины",
          value: compactMoney(totals.retailValue),
          hint: "по цене реализации",
          icon: Wallet,
        },
      ]}
    />
  );
}
