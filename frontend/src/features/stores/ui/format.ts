const DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });

export const date = (iso: string) => DATE.format(new Date(iso));

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter((part) => /\p{L}/u.test(part[0] ?? ""))
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
