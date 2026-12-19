import { groupSteps, type StepGroup } from "./step-summary";
import type { LeoStep } from "./types";

// Этап по набору инструментов, когда в каталоге нет точного названия действия.
const STAGE_BY_TOOLSET: Readonly<Record<string, string>> = {
  analytics: "data",
  orders: "orders",
  sales: "sales",
  catalog: "catalog",
  notes: "workspace",
  tasks: "workspace",
  boards: "workspace",
  files: "workspace",
  messages: "workspace",
  meetings: "workspace",
  calendar: "workspace",
  support: "workspace",
  whiteboards: "workspace",
  mail: "workspace",
  studio: "workspace",
  inventory: "data",
};

// Записи категорий, слова которых зависят от числа сгруппированных одинаковых шагов.
const CATEGORY_PLURAL_ACTIONS: Readonly<Record<string, string>> = {
  create: "inventory.create_category",
  rename: "inventory.rename_category",
  reparent: "inventory.reparent_category",
  markup: "inventory.category_markup",
  stock: "inventory.category_stock",
};

export interface StepWords {
  readonly key: string;
  readonly count?: number;
  readonly hideDetail?: boolean;
}

/** Ключ сообщения и число для множественной формы; неизвестный ключ интерфейс заменяет этапом. */
export function stepWords(action: string, detail: string | undefined, count = 1): StepWords {
  if (action === "inventory.edit_category") {
    if (detail === "move") return { key: "inventory.move_products", hideDetail: true };
    const key = detail ? CATEGORY_PLURAL_ACTIONS[detail] : undefined;
    return key ? { key, count, hideDetail: true } : { key: action, hideDetail: true };
  }
  if (action === "inventory.delete_category") {
    return detail ? { key: action, count } : { key: "inventory.delete_categories" };
  }
  return { key: action };
}

export function stageKey(action: string): string {
  const toolset = action.split(".")[0] ?? "";
  return `stages.${STAGE_BY_TOOLSET[toolset] ?? "other"}`;
}

/** Группирует соседние одинаковые действия и пересчитывает подписи с учётом их числа. */
export function groupLabeledSteps(
  steps: readonly LeoStep[],
  labelOf: (action: string, detail: string | undefined, count: number) => string,
): StepGroup[] {
  const grouped = groupSteps(steps, (step) => labelOf(step.action, step.detail, 1));
  return grouped.map((group) => {
    const hideDetail = stepWords(group.action, group.detail, group.count).hideDetail ?? false;
    return {
      ...group,
      label: labelOf(group.action, group.detail, group.count),
      detail: hideDetail ? undefined : group.detail,
    };
  });
}
