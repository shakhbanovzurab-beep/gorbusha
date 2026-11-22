import { Boxes, Factory, Star, Truck } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { integer } from "@/features/store-portal/domain/format";

import type { SupplierProfile } from "../domain/supplier";
import type { SupplierStats } from "../model/supplier-stats";

/** The directory at a glance: partners, their reach in the catalogue, rating and delivery speed. */
export function SuppliersStats({
  suppliers,
  stats,
}: {
  suppliers: SupplierProfile[];
  stats: Record<string, SupplierStats>;
}) {
  const covered = suppliers.filter((supplier) => (stats[supplier.id]?.products ?? 0) > 0).length;
  const rating = suppliers.reduce((sum, supplier) => sum + supplier.rating, 0) / Math.max(suppliers.length, 1);
  const delivery = suppliers.reduce((sum, supplier) => sum + supplier.deliveryDays, 0) / Math.max(suppliers.length, 1);

  return (
    <StatCards
      items={[
        {
          key: "total",
          label: "Поставщиков",
          value: integer(suppliers.length),
          hint: "в каталоге платформы",
          icon: Factory,
        },
        { key: "covered", label: "С товарами", value: integer(covered), hint: "готовы к заказу", icon: Boxes },
        {
          key: "rating",
          label: "Средний рейтинг",
          value: rating.toFixed(1),
          hint: "по отзывам магазинов",
          icon: Star,
        },
        {
          key: "delivery",
          label: "Средняя доставка",
          value: `${delivery.toFixed(0)} дн.`,
          hint: "до склада магазина",
          icon: Truck,
        },
      ]}
    />
  );
}
