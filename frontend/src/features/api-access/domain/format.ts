const TIME = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

const sameDay = (left: Date, right: Date) =>
  left.getFullYear() === right.getFullYear() &&
  left.getMonth() === right.getMonth() &&
  left.getDate() === right.getDate();

/** «сегодня, 14:20» или «12 ноя, 09:05» — компактно и без зависимости от локали браузера. */
export function moment(at: number): string {
  const date = new Date(at);
  const now = new Date();
  if (sameDay(date, now)) return `сегодня, ${TIME.format(date)}`;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(date, yesterday)) return `вчера, ${TIME.format(date)}`;
  return `${DATE.format(date)}, ${TIME.format(date)}`;
}

export function minutesAgo(at: number): string {
  const minutes = Math.max(0, Math.round((Date.now() - at) / 60_000));
  if (minutes < 1) return "только что";
  if (minutes < 60) return `${minutes} мин назад`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} ч назад`;
  return `${Math.round(hours / 24)} дн назад`;
}

export const count = (value: number) => INTEGER.format(value);

/** Тело примера в JSON с отступами. */
export const json = (value: unknown) => JSON.stringify(value, null, 2);

export const statusTone = (status: number) => {
  if (status >= 500) return "bg-destructive/10 text-destructive";
  if (status >= 400) return "bg-amber-500/10 text-amber-700 dark:text-amber-400";
  return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400";
};

export const keyTone = (status: string) => {
  if (status === "active")
    return "border-emerald-300/60 text-emerald-700 dark:border-emerald-900 dark:text-emerald-400";
  if (status === "revoked") return "border-destructive/30 text-destructive";
  return "border-amber-300/60 text-amber-700 dark:border-amber-900 dark:text-amber-400";
};
