import { Check, Clock3, type LucideIcon, Undo2 } from "lucide-react";

import type { SaleStatus } from "../domain/sale";

/**
 * Значок и цвет статуса: одни и те же у метки в шапке и у выбранной кнопки статуса. Тёмные варианты названы явно:
 * у кнопки свои тёмные фон и граница, и без них цвет статуса не виден.
 */
export const SALE_STATUS_LOOK: Record<SaleStatus, { icon: LucideIcon; tone: string }> = {
  paid: {
    icon: Check,
    tone: "border-sky-500/30 bg-sky-500/10 text-sky-600 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-400",
  },
  pending: {
    icon: Clock3,
    tone: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-400",
  },
  refunded: {
    icon: Undo2,
    tone: "border-foreground/30 bg-muted text-foreground dark:border-foreground/30 dark:bg-muted",
  },
};
