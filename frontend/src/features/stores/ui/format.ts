const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const MONEY = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 });
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });

export const integer = (value: number) => INTEGER.format(value);

export const money = (value: number) => MONEY.format(value);

/** Compact rubles for cards and table cells: 8,9 млн ₽. */
export const compactMoney = (value: number) => `${COMPACT.format(value)} ₽`;

export const date = (iso: string) => DATE.format(new Date(iso));

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter((part) => /\p{L}/u.test(part[0] ?? ""))
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
