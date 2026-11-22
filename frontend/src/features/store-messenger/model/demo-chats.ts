import type { Chat, Message, MessageContent, MessageFrom } from "@/features/messenger/domain/types";

const now = Date.now();
const minutesAgo = (minutes: number) => now - minutes * 60_000;
let sequence = 0;

const message = (from: MessageFrom, at: number, content: MessageContent): Message => ({
  id: `store-seed-${++sequence}`,
  from,
  at,
  read: from === "me" ? true : undefined,
  ...content,
});

const text = (from: MessageFrom, at: number, value: string) => message(from, at, { kind: "text", text: value });

const chat = (id: string, name: string, phone: string, online: boolean, unread: number, messages: Message[]): Chat => ({
  id,
  name,
  phone,
  online,
  unread,
  messages,
  pinned: false,
  blocked: false,
});

/** Conversations of the shop with its suppliers; ids match the supplier directory. */
export const DEMO_STORE_CHATS: Chat[] = [
  chat("sup-techno", "ТехноЛайн", "+7 (495) 221-18-40", true, 2, [
    text("me", minutesAgo(96), "Здравствуйте! Нужен iPhone 15 Pro 256 ГБ — 4 штуки и AirPods Pro 2 — 3 штуки."),
    text("them", minutesAgo(88), "Добрый день! Есть в наличии. Оформил заказ ЗК-2048, отгрузка завтра."),
    text("them", minutesAgo(34), "К заказу добавили чехлы MagSafe — 4 штуки, как вы просили."),
    text("them", minutesAgo(12), "Пришлите, пожалуйста, подтверждение оплаты."),
  ]),
  chat("sup-smirnov", "Смирнов А. В.", "+7 (812) 445-09-17", true, 0, [
    text("them", minutesAgo(160), "Заказ ЗК-2047 подтверждён, собираем на складе."),
    text("me", minutesAgo(140), "Спасибо! Когда ожидать отгрузку?"),
    text("them", minutesAgo(132), "Завтра передадим транспортной компании, трек пришлём в почту."),
  ]),
  chat("sup-global", "Global Devices", "+7 (495) 780-33-25", false, 1, [
    text("me", minutesAgo(420), "Добрый день! Подскажите статус заказа ЗК-2046."),
    text("them", minutesAgo(400), "Партия передана перевозчику, доставка завтра до 18:00."),
    text("them", minutesAgo(390), "Проверьте, пожалуйста, комплектацию при приёмке."),
  ]),
  chat("store-support", "Поддержка платформы", "+7 (800) 555-35-35", false, 0, [
    text("me", minutesAgo(1_440), "Как пригласить сотрудника в кабинет магазина?"),
    text(
      "them",
      minutesAgo(1_430),
      "Откройте настройки профиля и отправьте приглашение на почту коллеги. Доступ можно ограничить заказами.",
    ),
  ]),
];
