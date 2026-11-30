import { useTranslations } from "use-intl";

import { ORDER_SOURCES, type Order, type OrderSource } from "../domain/orders";

/** Два источника продаж: заказы из кабинета магазина и заказы, отправленные через API. */
export function OrderSourceTabs({
  orders,
  value,
  onChange,
}: {
  orders: Order[];
  value: OrderSource;
  onChange: (source: OrderSource) => void;
}) {
  const t = useTranslations("shell");
  return (
    <div
      className="flex w-fit items-center gap-0.5 rounded-lg border bg-muted/50 p-0.5"
      role="group"
      aria-label={t("nav.orderSource")}
    >
      {ORDER_SOURCES.map((option) => {
        const count = orders.filter((order) => order.source === option.key).length;
        const active = value === option.key;
        return (
          <button
            key={option.key}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(option.key)}
            className={
              active
                ? "flex h-7 items-center gap-1.5 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
                : "flex h-7 items-center gap-1.5 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
            }
          >
            {t(option.labelKey)}
            <span className="text-xs tabular-nums opacity-60">{count}</span>
          </button>
        );
      })}
    </div>
  );
}
