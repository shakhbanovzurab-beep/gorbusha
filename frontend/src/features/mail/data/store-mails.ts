import type { Mail } from "../domain/mail";

const DAY = 86_400_000;
const now = Date.now();
const at = (offsetMs: number) => new Date(now - offsetMs).toISOString();
const daysAgo = (days: number) => at(days * DAY);
const hoursAgo = (hours: number) => at(hours * 3_600_000);

const SHOP = { name: "ТехноМир", email: "hello@technomir.ru" };
const TECHNO = { name: "ТехноЛайн", email: "sales@technoline.ru" };
const SMIRNOV = { name: "Смирнов А. В.", email: "opt@smirnov-devices.ru" };
const GLOBAL = { name: "Global Devices", email: "hello@globaldevices.ru" };

type MailOptions = Partial<Omit<Mail, "id" | "accountId" | "from" | "subject" | "body" | "receivedAt">>;

const mail = (
  id: string,
  from: Mail["from"],
  subject: string,
  body: string,
  receivedAt: string,
  options: MailOptions = {},
): Mail => ({
  id,
  accountId: 1,
  from,
  to: [SHOP],
  subject,
  body,
  receivedAt,
  folder: "inbox",
  isRead: false,
  isPinned: false,
  isPriority: false,
  labels: [],
  ...options,
});

/** The shop's mailbox: supplier price updates, order confirmations and delivery paperwork. */
export const storeMails: Mail[] = [
  mail(
    "store-mail-1",
    TECHNO,
    "Обновили прайс на Apple",
    "Добрый день!\n\nС сегодняшнего дня цены на iPhone 15 Pro и AirPods Pro 2 снижены. Новый прайс во вложении, остатки обновлены в каталоге платформы.\n\nЕсли планируете закупку на этой неделе, можем зафиксировать текущую цену до пятницы.\n\nС уважением,\nАзамат, ТехноЛайн",
    at(24 * 60_000),
    {
      isPinned: true,
      isPriority: true,
      labels: ["Прайс", "Apple"],
      attachments: [{ id: "store-price", name: "price_list_21_11.xlsx", size: 48_120, kind: "document" }],
    },
  ),
  mail(
    "store-mail-2",
    SMIRNOV,
    "Заказ ЗК-2047 подтверждён",
    "Здравствуйте!\n\nПодтверждаем заказ ЗК-2047: Samsung Galaxy S24 Ultra — 5 шт., Galaxy Buds2 Pro — 5 шт. Собираем на складе в Санкт-Петербурге, отгрузка транспортной компанией завтра.\n\nОжидаемый срок доставки — 2 дня. Трек-номер пришлём отдельным письмом.\n\nАлексей Смирнов",
    hoursAgo(2),
    { isPriority: true, labels: ["Заказы", "Samsung"] },
  ),
  mail(
    "store-mail-3",
    GLOBAL,
    "Отгрузка по заказу ЗК-2046",
    "Добрый день!\n\nLG OLED55 C4 и Dyson V15 Detect переданы перевозчику. Трек-номер: GD-884219. Доставка на склад магазина ожидается завтра до 18:00.\n\nПожалуйста, проверьте комплектацию при приёмке.\n\nМария Ким, Global Devices",
    hoursAgo(5),
    { isRead: true, labels: ["Доставка"] },
  ),
  mail(
    "store-mail-4",
    TECHNO,
    "Новая партия iPhone 15 Pro",
    "Добрый день!\n\nНа склад поступила партия iPhone 15 Pro 256 ГБ в чёрном и титановом цвете. Количество ограничено, приоритет — подтверждённым заказам.\n\nЕсли нужно больше, сообщите до конца дня: постараемся добрать у партнёра.\n\nАзамат, ТехноЛайн",
    daysAgo(1),
    { isRead: true, labels: ["Наличие", "Apple"] },
  ),
  mail(
    "store-mail-5",
    SMIRNOV,
    "Предзаказ: фиксируем цены до пятницы",
    "Здравствуйте!\n\nМожем зафиксировать цены на Xiaomi 14 и Redmi Watch 4 по предзаказу до пятницы. Отгрузка — по мере поступления на склад, срок 3–5 дней.\n\nПришлите, пожалуйста, ориентировочные объёмы.\n\nАлексей Смирнов",
    daysAgo(2),
    { isRead: true, labels: ["Предзаказ", "Xiaomi"] },
  ),
  mail(
    "store-mail-6",
    GLOBAL,
    "Счёт на оплату по заказу ЗК-2041",
    "Добрый день!\n\nВо вложении счёт на оплату по заказу ЗК-2041. Просим оплатить до конца недели, после этого отгрузим партию со склада.\n\nСпасибо за сотрудничество.\n\nМария Ким, Global Devices",
    daysAgo(3),
    {
      isRead: true,
      labels: ["Документы"],
      attachments: [{ id: "store-invoice", name: "invoice-2041.pdf", size: 182_400, kind: "document" }],
    },
  ),
  mail(
    "store-mail-7",
    SHOP,
    "Re: Обновили прайс на Apple",
    "Здравствуйте!\n\nСпасибо, прайс получили. Зафиксируйте, пожалуйста, цену на iPhone 15 Pro 256 ГБ на текущем уровне — планируем заказ на этой неделе.\n\nИгорь Лебедев, ТехноМир",
    daysAgo(1),
    { to: [TECHNO], folder: "sent", isRead: true, labels: ["Прайс"] },
  ),
  mail(
    "store-mail-8",
    GLOBAL,
    "Договор поставки подписан",
    "Добрый день!\n\nВозвращаем подписанный договор поставки. Спасибо за сотрудничество, ждём первые заказы.\n\nМария Ким, Global Devices",
    daysAgo(10),
    {
      folder: "archive",
      isRead: true,
      labels: ["Документы"],
      attachments: [{ id: "store-contract", name: "contract-global.pdf", size: 402_300, kind: "document" }],
    },
  ),
];
