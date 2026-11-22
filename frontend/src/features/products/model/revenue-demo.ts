import type { RevenueRecord } from "./revenue";

export const REVENUE_EMPLOYEES = [
  { id: "arham", name: "Архам Кхан" },
  { id: "anna", name: "Анна Смирнова" },
  { id: "timur", name: "Тимур Каримов" },
  { id: "maria", name: "Мария Волкова" },
] as const;

export const REVENUE_DEPARTMENTS = [
  { id: "sales", name: "Продажи" },
  { id: "purchasing", name: "Закупки" },
  { id: "analytics", name: "Аналитика" },
  { id: "support", name: "Поддержка" },
] as const;

export const REVENUE_DIRECTIONS = [
  { id: "phones", name: "Смартфоны" },
  { id: "laptops", name: "Ноутбуки" },
  { id: "accessories", name: "Аксессуары" },
  { id: "audio", name: "Аудио" },
] as const;

const EMPLOYEE_DEPARTMENT: Record<string, string> = {
  arham: "sales",
  anna: "sales",
  timur: "analytics",
  maria: "support",
};
const EMPLOYEE_DIRECTIONS: Record<string, readonly string[]> = {
  arham: ["phones", "laptops"],
  anna: ["phones", "accessories"],
  timur: ["laptops", "audio"],
  maria: ["accessories", "audio"],
};

const hash = (value: number) => {
  const x = Math.sin(value * 12.9898) * 43758.5453;
  return x - Math.floor(x);
};

export const dayKey = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

export const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());

let cache: RevenueRecord[] | null = null;

/** Two years of daily revenue: four records a day, quieter on weekends, stable across reloads. */
export function revenueRecords(): RevenueRecord[] {
  if (cache) return cache;
  const today = startOfDay(new Date());
  const records: RevenueRecord[] = [];
  for (let offset = 0; offset < 730; offset += 1) {
    const date = new Date(today);
    date.setDate(today.getDate() - offset);
    const dateText = dayKey(date);
    const weekend = date.getDay() === 0 || date.getDay() === 6 ? 0.55 : 1;
    for (const [index, employee] of REVENUE_EMPLOYEES.entries()) {
      const directions = EMPLOYEE_DIRECTIONS[employee.id] ?? ["phones"];
      const direction = directions[(offset + index) % directions.length];
      const base = 24_000 + hash(offset * 17 + index * 31) * 70_000;
      const wave = 1 + Math.sin(offset / 9 + index) * 0.12;
      records.push({
        date: dateText,
        employeeId: employee.id,
        departmentId: EMPLOYEE_DEPARTMENT[employee.id] ?? "sales",
        directionId: direction,
        amount: Math.round(base * weekend * wave),
      });
    }
  }
  cache = records;
  return records;
}
