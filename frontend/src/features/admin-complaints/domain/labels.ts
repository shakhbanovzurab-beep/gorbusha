import type { ComplaintStatus } from "./complaint";

export const STATUSES: ComplaintStatus[] = ["new", "reviewing", "confirmed", "rejected", "closed"];
export const STATUS_FILTERS = ["all", ...STATUSES] as const;

export const STATUS_LABELS: Record<ComplaintStatus | "all", string> = {
  all: "Все",
  new: "Новые",
  reviewing: "На рассмотрении",
  confirmed: "Подтверждены",
  rejected: "Отклонены",
  closed: "Закрыты",
};

export const STATUS_STYLE: Record<ComplaintStatus, string> = {
  new: "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-300",
  reviewing: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300",
  confirmed: "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300",
  rejected: "border-border bg-muted/60 text-muted-foreground",
  closed:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300",
};

export const REASONS: Record<string, string> = {
  fraud: "Мошенничество или обман",
  rules: "Нарушение правил платформы",
  false_info: "Недостоверная информация",
  service: "Некачественное обслуживание",
  suspicious: "Подозрительная деятельность",
  other: "Другая причина",
};

export const TARGETS: Record<string, string> = { supplier: "Поставщик", store: "Магазин" };

export const EVENT_KINDS: Record<string, string> = {
  status: "Статус",
  comment: "Внутренний комментарий",
  request_info: "Запрос информации",
  warning: "Предупреждение",
  restrict: "Временное ограничение",
  block: "Блокировка",
  unblock: "Разблокировка",
};

export function statusLabel(value: string): string {
  return STATUS_LABELS[value as ComplaintStatus] ?? value;
}

export function reasonLabel(value: string): string {
  return REASONS[value] ?? value;
}
