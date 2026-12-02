import type { ApiAccount, ApiScope } from "./contract";

export interface ScopeInfo {
  scope: ApiScope;
  label: string;
  description: string;
  group: "Каталог" | "Заказы" | "Партнёры" | "Интеграции";
}

/** Все права платформы: ключ получает только отмеченные, сервер проверяет их на каждом запросе. */
export const SCOPES: ScopeInfo[] = [
  {
    scope: "catalog:read",
    label: "Читать каталог",
    description: "Товары, цены и остатки по лучшим предложениям.",
    group: "Каталог",
  },
  {
    scope: "prices:read",
    label: "Читать закупочные цены",
    description: "Свои закупочные цены поставщика по SKU.",
    group: "Каталог",
  },
  {
    scope: "prices:write",
    label: "Обновлять цены",
    description: "Менять закупочную цену позиции по SKU. Загрузка прайс-файлов — в кабинете.",
    group: "Каталог",
  },
  {
    scope: "stock:read",
    label: "Читать остатки",
    description: "Актуальное наличие по складам и предложениям.",
    group: "Каталог",
  },
  {
    scope: "stock:write",
    label: "Обновлять остатки",
    description: "Передавать наличие из склада или Telegram-бота.",
    group: "Каталог",
  },
  {
    scope: "orders:read",
    label: "Читать заказы",
    description: "Заказы, статусы, состав и историю изменений.",
    group: "Заказы",
  },
  {
    scope: "orders:write",
    label: "Создавать и менять заказы",
    description: "Оформлять заказы и переводить их в следующий статус.",
    group: "Заказы",
  },
  {
    scope: "suppliers:read",
    label: "Читать поставщиков",
    description: "Справочник партнёров, условия и рейтинги.",
    group: "Партнёры",
  },
  {
    scope: "sales:read",
    label: "Читать продажи",
    description: "Продажи магазина по каналам, суммам и статусам.",
    group: "Заказы",
  },
  {
    scope: "sales:write",
    label: "Записывать продажи",
    description: "Передавать продажи из сайта, CRM или бота.",
    group: "Заказы",
  },
  {
    scope: "stores:read",
    label: "Читать магазины",
    description: "Магазины, которые заказывают у поставщика.",
    group: "Партнёры",
  },
  {
    scope: "webhooks:manage",
    label: "Управлять вебхуками",
    description: "Подписываться на события и получать доставки.",
    group: "Интеграции",
  },
  {
    scope: "telegram:manage",
    label: "Управлять Telegram",
    description: "Подключать бота и синхронизировать события.",
    group: "Интеграции",
  },
];

const SUPPLIER_SCOPES: ApiScope[] = [
  "catalog:read",
  "prices:read",
  "prices:write",
  "stock:read",
  "stock:write",
  "orders:read",
  "orders:write",
  "stores:read",
  "webhooks:manage",
  "telegram:manage",
];

const STORE_SCOPES: ApiScope[] = [
  "catalog:read",
  "stock:read",
  "orders:read",
  "orders:write",
  "suppliers:read",
  "sales:read",
  "sales:write",
  "webhooks:manage",
  "telegram:manage",
];

export const scopesFor = (account: ApiAccount): ScopeInfo[] => {
  const allowed = account === "supplier" ? SUPPLIER_SCOPES : STORE_SCOPES;
  return SCOPES.filter((item) => allowed.includes(item.scope));
};

export const scopeLabel = (scope: ApiScope) => SCOPES.find((item) => item.scope === scope)?.label ?? scope;

export interface ScopePreset {
  key: string;
  label: string;
  description: string;
  scopes: ApiScope[];
}

export const scopePresets = (account: ApiAccount): ScopePreset[] => {
  const read = scopesFor(account)
    .filter((item) => item.scope.endsWith(":read"))
    .map((item) => item.scope);
  return [
    { key: "read", label: "Только чтение", description: "Каталог, цены и заказы без изменений.", scopes: read },
    {
      key: "orders",
      label: "Заказы",
      description: "Чтение плюс оформление и смена статусов.",
      scopes: [...read, "orders:write"],
    },
    {
      key: "full",
      label: "Полный доступ",
      description: "Все права роли, включая вебхуки и Telegram.",
      scopes: scopesFor(account).map((item) => item.scope),
    },
  ];
};
