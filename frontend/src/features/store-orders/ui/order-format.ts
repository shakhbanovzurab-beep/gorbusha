import type { StoreDeliveryKind, StorePaymentStatus } from "../domain/order";

export const paymentLabel: Record<StorePaymentStatus, string> = {
  paid: "Оплачен",
  pending: "Ожидает оплаты",
};

export const deliveryLabel: Record<StoreDeliveryKind, string> = {
  pickup: "Самовывоз",
  courier: "Курьер",
  transport: "Транспортная компания",
};

export const paymentStyle: Record<StorePaymentStatus, string> = {
  paid: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  pending: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
};
