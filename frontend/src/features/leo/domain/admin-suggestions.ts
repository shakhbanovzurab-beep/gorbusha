/*
 * Leo's words in the admin panel: its ready-made questions and how its panel names the platform. The admin
 * panel is written in Russian only, so they live here rather than in the message catalogs (see docs/i18n.md).
 * The questions are those the operator's Leo answers with its tools (agent step 16, ADR 0098 LO-D6): the platform's
 * figures, every account's trade and correspondence, support tickets, complaints and promo codes.
 */

const ADMIN_DEFAULT = [
  "Сколько потратили на ИИ в этом месяце?",
  "Сколько новых аккаунтов за неделю?",
  "Как оценивают ответы Leo?",
];

const ADMIN_BY_PREFIX: readonly { prefix: string; suggestions: string[] }[] = [
  {
    prefix: "/admin/dashboard",
    suggestions: [
      "Сводка: расходы на ИИ, аккаунты и подписчики",
      "Какие поставщики продали больше всех за месяц?",
      "Спрогнозируй расходы на ИИ на месяц",
    ],
  },
  {
    prefix: "/admin/users",
    suggestions: [
      "Сколько аккаунтов зарегистрировалось за 30 дней?",
      "Найди человека по имени и покажи его аккаунт",
      "Сколько аккаунтов заморожено или ждёт удаления?",
    ],
  },
  {
    prefix: "/admin/support",
    suggestions: ["Какие обращения ждут ответа?", "Разбери самое старое открытое обращение"],
  },
  {
    prefix: "/admin/complaints",
    suggestions: ["Какие жалобы новые?", "Разбери последнюю жалобу и предложи решение"],
  },
  {
    prefix: "/admin/ai-models",
    suggestions: [
      "На какие модели уходит больше всего денег?",
      "Спрогнозируй расходы на месяц",
      "Сколько осталось на балансе OpenRouter?",
    ],
  },
];

export const isAdminPath = (pathname: string) => pathname === "/admin" || pathname.startsWith("/admin/");

export const adminSuggestions = (pathname: string) =>
  ADMIN_BY_PREFIX.find(({ prefix }) => pathname.startsWith(prefix))?.suggestions ?? ADMIN_DEFAULT;

/** The platform as Leo's panel names it: the header and what Leo reads there. */
export const PLATFORM_PLACE = {
  label: "Платформа",
  scope:
    "Вижу данные платформы: заказы и обороты поставщиков и магазинов, их переписку, разговоры людей с Leo, " +
    "обращения и жалобы. Каждое чтение переписки пишется в журнал аудита; действия — только на карточке.",
};
