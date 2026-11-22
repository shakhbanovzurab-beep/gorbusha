import type { Chat, Message, MessageContent, MessageFrom } from "../domain/types";

const now = Date.now();
const minutesAgo = (minutes: number) => now - minutes * 60_000;
let sequence = 0;

const message = (from: MessageFrom, at: number, content: MessageContent): Message => ({
  id: `seed-${++sequence}`,
  from,
  at,
  read: from === "me" ? true : undefined,
  ...content,
});
const text = (from: MessageFrom, at: number, value: string) => message(from, at, { kind: "text", text: value });
const image = (from: MessageFrom, at: number, name: string) =>
  message(from, at, { kind: "image", url: PARTY_PHOTO, name });
const location = (from: MessageFrom, at: number, lat: number, lon: number) =>
  message(from, at, { kind: "location", lat, lon, accuracy: 40 });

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

/** A small product photo so the demo already shows how images look in a conversation. */
const PARTY_PHOTO = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#0f766e"/><stop offset="1" stop-color="#0ea5e9"/></linearGradient></defs><rect width="640" height="420" fill="url(#g)"/><rect x="240" y="80" width="160" height="260" rx="28" fill="#0f172a"/><rect x="252" y="104" width="136" height="200" rx="12" fill="#e2e8f0"/><circle cx="320" cy="320" r="10" fill="#94a3b8"/><text x="40" y="60" fill="white" font-family="Arial" font-size="28" font-weight="700">Новая партия</text><text x="40" y="92" fill="white" opacity="0.8" font-family="Arial" font-size="18">iPhone 15 Pro · 12 шт.</text></svg>`,
)}`;

const INSTRUCTIONS = `data:text/plain;charset=utf-8,${encodeURIComponent(
  "Инструкция по выгрузке остатков\n\n1. Откройте раздел «Товары».\n2. Выберите «Экспорт».\n3. Скачайте файл и загрузите его в кабинет магазина.",
)}`;

/** The conversations with shops that the demo opens with. */
export const DEMO_CHATS: Chat[] = [
  chat("technomir", "ТехноМир", "+7 (495) 120-45-67", true, 2, [
    text("them", minutesAgo(24), "Добрый день! Подскажите, когда поступит новая партия iPhone 15 Pro?"),
    text("me", minutesAgo(21), "Здравствуйте! Поставка ожидается в пятницу, 27 ноября."),
    text("them", minutesAgo(18), "Отлично, спасибо! Тогда оформим заказ на 12 штук."),
    text("them", minutesAgo(9), "И ещё нужны чехлы — 30 штук."),
  ]),
  chat("gadget-plus", "Гаджет Плюс", "+7 (812) 330-21-08", true, 0, [
    text("me", minutesAgo(32), "Отправил вам обновлённый прайс на аксессуары."),
    text("them", minutesAgo(27), "Получили, спасибо. Проверим цены и вернёмся."),
  ]),
  chat("electrodom", "ЭлектроДом", "+7 (843) 205-77-10", false, 1, [
    text("them", minutesAgo(68), "Скиньте, пожалуйста, фото новой поставки холодильников."),
    text("me", minutesAgo(63), "Сейчас подготовлю и отправлю."),
    image("me", minutesAgo(58), "postavka-holodilnikov.jpg"),
    text("them", minutesAgo(52), "Отлично, берём две модели. Пришлите документы по партии."),
  ]),
  chat("mobila", "Мобила", "+7 (383) 210-55-32", true, 0, [
    text("them", minutesAgo(95), "Созвонимся завтра в 11:00?"),
    text("me", minutesAgo(90), "Да, удобно. Скинул геопозицию склада."),
    location("me", minutesAgo(88), 55.0302, 82.9204),
  ]),
  chat("audiolab", "АудиоЛаб", "+7 (495) 660-18-24", false, 3, [
    text("them", minutesAgo(130), "Нужны наушники Sony WH-1000XM5 — 20 штук."),
    text("them", minutesAgo(126), "Есть в наличии?"),
    text("them", minutesAgo(121), "И какая будет цена при опте?"),
  ]),
  chat("smart-city", "Смарт Сити", "+7 (343) 380-12-90", false, 0, [
    text("them", minutesAgo(300), "Как настроить выгрузку остатков?"),
    text("me", minutesAgo(292), "Отправил инструкцию в файле."),
    message("me", minutesAgo(290), {
      kind: "document",
      url: INSTRUCTIONS,
      name: "instrukciya-po-ostatkam.txt",
      size: 214,
    }),
  ]),
  chat("laptop24", "Ноутбук 24", "+7 (831) 420-66-15", true, 0, [
    text("me", minutesAgo(480), "Договор подписан, доступ в кабинет открыт."),
    text("them", minutesAgo(466), "Спасибо! Уже заходим."),
  ]),
  chat("digitalsklad", "Цифровой склад", "+7 (861) 290-44-71", false, 0, [
    text("them", minutesAgo(1440), "Спасибо за быструю доставку!"),
    text("me", minutesAgo(1435), "Рады помочь 🙂"),
  ]),
];
