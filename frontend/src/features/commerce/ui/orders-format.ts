import type { DeliveryKind, PaymentStatus } from "../domain/orders";

const MONEY = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const TIME = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });

export const money = (value: number) => MONEY.format(value);

export const integer = (value: number) => INTEGER.format(value);

export const compactMoney = (value: number) => `${COMPACT.format(value)} ₽`;

const time = (at: number) => TIME.format(new Date(at));
const date = (at: number) => DATE.format(new Date(at));
const sameDay = (left: number, right: number) => {
  const a = new Date(left);
  const b = new Date(right);
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
};

/** "сегодня, 14:20" for today, otherwise the date and time. */
export const createdLabel = (at: number) =>
  sameDay(at, Date.now()) ? `сегодня, ${time(at)}` : `${date(at)}, ${time(at)}`;

export const createdShort = (at: number) => (sameDay(at, Date.now()) ? time(at) : date(at));

export const paymentLabel: Record<PaymentStatus, string> = { paid: "Оплачен", pending: "Ожидает оплаты" };

export const deliveryLabel: Record<DeliveryKind, string> = {
  pickup: "Самовывоз",
  courier: "Курьер",
  transport: "Транспортная компания",
};

export const paymentStyle: Record<PaymentStatus, string> = {
  paid: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  pending: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
};

export const itemsLabel = (count: number) => {
  if (count === 1) return "1 позиция";
  if (count >= 2 && count <= 4) return `${count} позиции`;
  return `${count} позиций`;
};

export const unitsLabel = (count: number) => {
  if (count === 1) return "1 товар";
  if (count >= 2 && count <= 4) return `${count} товара`;
  return `${count} товаров`;
};
