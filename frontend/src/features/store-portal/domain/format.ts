const DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
const DATE_YEAR = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });
const TIME = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const MONEY = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });

export const money = (value: number) => MONEY.format(value);

export const integer = (value: number) => INTEGER.format(value);

/** Compact rubles for cards and charts: 8,9 млн ₽. */
export const compactMoney = (value: number) => `${COMPACT.format(value)} ₽`;

export const date = (value: string | number) => DATE_YEAR.format(new Date(value));

export const shortDate = (value: string | number) => DATE.format(new Date(value));

export const time = (value: string | number) => TIME.format(new Date(value));

const sameDay = (left: number, right: number) => {
  const a = new Date(left);
  const b = new Date(right);
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
};

/** "сегодня, 14:20" for today, otherwise the date and time. */
export const moment = (at: number) => (sameDay(at, Date.now()) ? `сегодня, ${time(at)}` : `${date(at)}, ${time(at)}`);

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

export const initials = (name: string) =>
  name
    .replace(/[«»"]/g, "")
    .split(/\s+/)
    .filter((part) => /\p{L}/u.test(part[0] ?? ""))
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
