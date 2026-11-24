import { Boxes, Factory, Star, Truck } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { integer } from "@/features/store-portal/domain/format";

import type { SupplierProfile } from "../domain/supplier";

/** The directory at a glance: partners, their reach in the catalogue, rating and delivery speed. */
export function SuppliersStats({ suppliers }: { suppliers: SupplierProfile[] }) {
  const covered = suppliers.filter((supplier) => supplier.products > 0).length;
  const rated = suppliers.filter((supplier) => supplier.rating !== null);
  const ratedTotal = rated.reduce((sum, supplier) => sum + (supplier.rating ?? 0), 0);
  const timed = suppliers.filter((supplier) => supplier.deliveryDays !== null);
  const deliveryTotal = timed.reduce((sum, supplier) => sum + (supplier.deliveryDays ?? 0), 0);
  const rating = ratedTotal / Math.max(rated.length, 1);
  const delivery = deliveryTotal / Math.max(timed.length, 1);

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
          value: rated.length === 0 ? "—" : rating.toFixed(1),
          hint: "по отзывам магазинов",
          icon: Star,
        },
        {
          key: "delivery",
          label: "Средняя доставка",
          value: timed.length === 0 ? "—" : `${delivery.toFixed(0)} дн.`,
          hint: "до склада магазина",
          icon: Truck,
        },
      ]}
    />
  );
}
