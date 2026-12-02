import type { ApiAccount } from "../domain/contract";

export interface IntegrationScenario {
  id: string;
  title: string;
  summary: string;
  accounts: ApiAccount[];
  steps: { title: string; text: string; endpoint: string }[];
}

/** Готовые сценарии: с них проще всего начать свою интеграцию. */
export const SCENARIOS: IntegrationScenario[] = [
  {
    id: "telegram-supplier",
    title: "Telegram-бот поставщика",
    summary: "Бот принимает цены и остатки по SKU, а заказы магазинов отдаёт по команде.",
    accounts: ["supplier"],
    steps: [
      {
        title: "Подключите бота",
        text: "Токен из @BotFather и чат для команд — в разделе Telegram.",
        endpoint: "PUT /v1/api-access/{account}/telegram",
      },
      {
        title: "Обновляйте цены",
        text: "Команда /price присылает закупочную цену по SKU.",
        endpoint: "PUT /v1/open/prices/{sku}",
      },
      {
        title: "Обновляйте остатки",
        text: "Склад присылает наличие — команда /stock передаёт его сразу.",
        endpoint: "PUT /v1/open/stock/{sku}",
      },
      {
        title: "Смотрите заказы",
        text: "Команда /orders показывает последние заказы магазинов.",
        endpoint: "GET /v1/open/orders",
      },
    ],
  },
  {
    id: "telegram-store",
    title: "Продажи магазина в Telegram",
    summary: "Магазин записывает продажи и смотрит свои заказы прямо в чате.",
    accounts: ["store"],
    steps: [
      {
        title: "Подключите бота",
        text: "Укажите чат магазина и события, которые нужны.",
        endpoint: "PUT /v1/api-access/{account}/telegram",
      },
      {
        title: "Записывайте продажи",
        text: "Команда /sale фиксирует продажу по SKU, количеству и цене.",
        endpoint: "POST /v1/open/sales",
      },
      {
        title: "Смотрите заказы",
        text: "Команда /orders показывает последние заказы магазина.",
        endpoint: "GET /v1/open/orders",
      },
      {
        title: "Получайте события",
        text: "Изменения статуса приходят на HTTPS-вебхук.",
        endpoint: "order.status_changed",
      },
    ],
  },
  {
    id: "erp-sync",
    title: "CRM или ERP",
    summary: "Учётная система держит каталог и заказы синхронными без ручного ввода.",
    accounts: ["supplier", "store"],
    steps: [
      {
        title: "Выгрузите каталог",
        text: "Первичная синхронизация товаров, цен и остатков.",
        endpoint: "GET /v1/open/catalog/products",
      },
      {
        title: "Подпишитесь на изменения",
        text: "Вебхук получает только изменившиеся позиции.",
        endpoint: "POST /v1/api-access/{account}/webhooks",
      },
      {
        title: "Сверяйте заказы",
        text: "Опрос заказов по курсору и повторная сверка раз в сутки.",
        endpoint: "GET /v1/open/orders",
      },
      {
        title: "Меняйте статусы",
        text: "ERP переводит заказ в работе или отменяет его.",
        endpoint: "PATCH /v1/open/orders/{id}",
      },
    ],
  },
  {
    id: "ai-agent",
    title: "AI-агент закупщика",
    summary: "Агент ищет лучшую цену и готовит заказ, оставляя подтверждение человеку.",
    accounts: ["store"],
    steps: [
      {
        title: "Дайте ключ только на чтение",
        text: "Для поиска достаточно catalog:read и suppliers:read.",
        endpoint: "catalog:read",
      },
      {
        title: "Найдите предложение",
        text: "Агент сравнивает цену и срок доставки.",
        endpoint: "GET /v1/open/catalog/products",
      },
      {
        title: "Подготовьте заказ",
        text: "Ключ с orders:write создаёт заказ после подтверждения человеком.",
        endpoint: "POST /v1/open/orders",
      },
      {
        title: "Следите за лимитами",
        text: "Журнал покажет каждый вызов агента и ошибки прав.",
        endpoint: "Журнал запросов",
      },
    ],
  },
];

export const scenariosFor = (account: ApiAccount) =>
  SCENARIOS.filter((scenario) => scenario.accounts.includes(account));
