export const COMPLAINT_REASONS = [
  { value: "fraud", label: "Мошенничество или обман" },
  { value: "rules", label: "Нарушение правил платформы" },
  { value: "false_info", label: "Недостоверная информация" },
  { value: "service", label: "Некачественное обслуживание" },
  { value: "suspicious", label: "Подозрительная деятельность" },
  { value: "other", label: "Другая причина" },
] as const;

export type ComplaintReason = (typeof COMPLAINT_REASONS)[number]["value"];
