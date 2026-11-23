import type { ApiAccount, WebhookEvent } from "./contract";

export interface ApiProfile {
  account: ApiAccount;
  roleName: string;
  lead: string;
  telegramLead: string;
  telegramSteps: string[];
  docsIntro: string;
}

/** Одинаковый экран API для двух ролей: права, примеры и Telegram-сценарии зависят от стороны. */
export const API_PROFILES: Record<ApiAccount, ApiProfile> = {
  supplier: {
    account: "supplier",
    roleName: "Поставщик",
    lead: "Каталог, прайсы, остатки и заказы магазинов — через ключ или собственного бота.",
    telegramLead:
      "Бот принимает прайс-файлы и остатки из Telegram и передаёт их в каталог. Заказы магазинов приходят в чат.",
    telegramSteps: [
      "Создайте бота у @BotFather и пришлите его токен.",
      "Выберите чат для заказов и уведомлений.",
      "Отправьте боту CSV или XLSX с ценами — платформа обновит прайс.",
      "Включите события: новый заказ и смена статуса.",
    ],
    docsIntro: "Открытый API поставщика: магазины и ваши сервисы видят актуальные цены, остатки и заказы.",
  },
  store: {
    account: "store",
    roleName: "Магазин",
    lead: "Каталог поставщиков, заказы и статусы — через ключ, CRM, ERP или Telegram-бота.",
    telegramLead:
      "Бот присылает свежие прайс-листы и помогает оформить заказ в пару сообщений. Статусы заказов приходят обратно.",
    telegramSteps: [
      "Создайте бота у @BotFather и пришлите его токен.",
      "Выберите чат закупщика для прайсов и заказов.",
      "Подпишитесь на обновления цен и остатков.",
      "Отправляйте заказы поставщикам прямо из Telegram.",
    ],
    docsIntro: "Открытый API магазина: каталог поставщиков, цены, остатки и заказы в одной интеграции.",
  },
};

/** События, на которые может подписаться роль: поставщику важны заказы, магазину — цены и остатки. */
export const eventsFor = (account: ApiAccount): { event: WebhookEvent; label: string; description: string }[] => {
  const catalog = [
    {
      event: "catalog.price_changed" as const,
      label: "Цена изменилась",
      description: "Поставщик обновил цену предложения.",
    },
    {
      event: "catalog.stock_changed" as const,
      label: "Остаток изменился",
      description: "Появился или закончился товар.",
    },
    {
      event: "price_list.updated" as const,
      label: "Прайс обновлён",
      description: "Загружен новый прайс-лист.",
    },
  ];
  const orders = [
    {
      event: "order.created" as const,
      label: "Новый заказ",
      description: "Магазин оформил заказ.",
    },
    {
      event: "order.status_changed" as const,
      label: "Статус заказа",
      description: "Заказ перешёл в следующий статус.",
    },
  ];
  const sales = [
    {
      event: "sale.recorded" as const,
      label: "Новая продажа",
      description: "Магазин записал продажу из внешнего канала.",
    },
  ];
  return account === "supplier" ? [...orders, ...catalog] : [...catalog, ...orders, ...sales];
};
