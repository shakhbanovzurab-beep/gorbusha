import { AlertTriangle, Boxes, Factory, ShoppingCart, Store } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";
import { pluralizeRu } from "@/lib/plural";

import { DASHBOARD_PERIODS, type EcosystemReport } from "../model/ecosystem-types";

/** The operating numbers of the ecosystem: both bases, one order funnel, the catalogue and attention. */
export function EcosystemKpis({ report }: { report: EcosystemReport }) {
  const periodLabel = DASHBOARD_PERIODS.find((period) => period.key === report.period)?.label.toLocaleLowerCase() ?? "";
  const issues =
    report.attention.newIncoming +
    report.attention.drafts +
    report.attention.inTransit +
    report.attention.outOfStock +
    report.attention.pausedStores;

  return (
    <StatCards
      columns={3}
      items={[
        {
          key: "stores",
          label: "Магазины",
          value: integer(report.stores.total),
          hint: `${integer(report.stores.active)} активны · ${integer(report.stores.paused)} на паузе · ${integer(report.stores.pending)} на модерации`,
          icon: Store,
        },
        {
          key: "suppliers",
          label: "Поставщики",
          value: integer(report.suppliers.total),
          hint: `${integer(report.suppliers.verified)} проверены платформой`,
          icon: Factory,
        },
        {
          key: "orders",
          label: "Заказы",
          value: integer(report.orders.count),
          hint: `${compactMoney(report.orders.amount)} · ${integer(report.orders.units)} шт. · ${periodLabel}`,
          icon: ShoppingCart,
        },
        {
          key: "catalog",
          label: "Товары в каталоге",
          value: integer(report.catalog.products),
          hint: `${integer(report.catalog.inStock)} в наличии · ${integer(report.catalog.outOfStock)} без остатка · ${integer(report.catalog.noStockData)} без данных`,
          icon: Boxes,
        },
        {
          key: "attention",
          label: "Требует внимания",
          value: integer(issues),
          hint: `${integer(report.attention.newIncoming)} новых · ${integer(report.attention.drafts)} ${pluralizeRu(report.attention.drafts, ["черновик", "черновика", "черновиков"])} · ${integer(report.attention.inTransit)} в пути`,
          icon: AlertTriangle,
        },
        {
          key: "new-stores",
          label: "Новые магазины",
          value: integer(report.stores.newInPeriod),
          hint: `за ${periodLabel}`,
          icon: Store,
        },
      ]}
    />
  );
}
