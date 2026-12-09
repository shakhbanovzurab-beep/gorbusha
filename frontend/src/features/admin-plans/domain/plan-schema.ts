import { z } from "zod";

import { CURRENCIES, PLAN_NAME_MAX, type Prices } from "./contract";
import { pricesSchema } from "./schema";

const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

const limit = (label: string, max: number) =>
  z
    .int({ error: `${label}: укажите целое число или оставьте поле пустым.` })
    .min(0, `${label}: не меньше 0.`)
    .max(max, `${label}: слишком большое значение.`)
    .nullable();

export const planFields = z.object({
  name: z
    .string({ error: "Укажите название тарифа." })
    .trim()
    .min(1, "Укажите название тарифа.")
    .max(PLAN_NAME_MAX, `Название — не длиннее ${PLAN_NAME_MAX} символов.`),
  slug: z
    .string({ error: "Укажите slug." })
    .trim()
    .min(2, "Slug — от 2 до 40 символов.")
    .max(40, "Slug — от 2 до 40 символов.")
    .regex(SLUG_PATTERN, "Slug: только строчные латинские буквы, цифры и дефисы между ними."),
  price_monthly: pricesSchema("Цена в месяц"),
  price_yearly: pricesSchema("Цена в год"),
  limits: z.object({
    meeting_minutes_per_month: limit("Минуты встреч в месяц", 1_000_000),
    file_manager_gb: limit("File Manager", 1_000_000),
    knowledge_base_mb: limit("База знаний", 100_000_000),
    room_participants: z
      .int({ error: "Участников в звонке: укажите целое число или оставьте поле пустым." })
      .min(2, "Участников в звонке: от 2 до 1000.")
      .max(1_000, "Участников в звонке: от 2 до 1000.")
      .nullable(),
  }),
});

type PlanFields = z.infer<typeof planFields>;

function paid(prices: Prices, period: "price_monthly" | "price_yearly", ctx: z.RefinementCtx) {
  const zero = CURRENCIES.find((currency) => prices[currency] <= 0);
  if (zero) {
    ctx.addIssue({
      code: "custom",
      path: [period, zero],
      message: "Тарифов без цены больше нет: укажите цену больше нуля во всех валютах.",
    });
  }
}

function checkPlan(plan: PlanFields, ctx: z.RefinementCtx) {
  paid(plan.price_monthly, "price_monthly", ctx);
  paid(plan.price_yearly, "price_yearly", ctx);
}

export const planDraftSchema = planFields.superRefine(checkPlan);
