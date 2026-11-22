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
    summary: "Бот принимает прайс и остатки, а заказы магазинов присылает в рабочий чат.",
    accounts: ["supplier"],
    steps: [
      {
        title: "Подключите бота",
        text: "Токен из @BotFather и чат для заказов — в разделе Telegram.",
        endpoint: "POST /v1/telegram/connect",
      },
      {
        title: "Загружайте прайс",
        text: "Бот разбирает CSV и обновляет цены через API.",
        endpoint: "PUT /v1/open/prices/{sku}",
      },
      {
        title: "Обновляйте остатки",
        text: "Склад присылает наличие — бот передаёт его сразу.",
        endpoint: "PUT /v1/open/stock/{sku}",
      },
      {
        title: "Получайте заказы",
        text: "Событие order.created приходит в чат с составом и суммой.",
        endpoint: "order.created",
      },
    ],
  },
  {
    id: "telegram-store",
    title: "Закупки магазина в Telegram",
    summary: "Свежие прайсы приходят в чат, заказ оформляется ответом на сообщение.",
    accounts: ["store"],
    steps: [
      {
        title: "Подключите бота",
        text: "Укажите чат закупщика и события цен и остатков.",
        endpoint: "POST /v1/telegram/connect",
      },
      {
        title: "Следите за ценами",
        text: "Изменение цены или остатка приходит сообщением.",
        endpoint: "catalog.price_changed",
      },
      {
        title: "Оформите заказ",
        text: "Ответ на сообщение создаёт заказ у поставщика.",
        endpoint: "POST /v1/open/orders",
      },
      {
        title: "Дождитесь статуса",
        text: "Подтверждение и отправка обновляют заказ и чат.",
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
        endpoint: "POST /v1/webhooks",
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
        text: "Ключ с orders:write создаёт черновик после подтверждения.",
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
