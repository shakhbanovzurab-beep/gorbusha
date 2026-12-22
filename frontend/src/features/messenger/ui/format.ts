import type { Message } from "../domain/types";

const dayKey = (value: number | Date) => {
  const date = new Date(value);
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
};
const yesterdayKey = () => {
  const date = new Date();
  date.setDate(date.getDate() - 1);
  return dayKey(date);
};

const CLOCK = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const LIST_DATE = new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit" });
const DAY_DATE = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long" });

const MEGABYTES = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

export const clock = (at: number) => CLOCK.format(new Date(at));

/** The chat list's timestamp: time today, "Вчера", then the date. */
export const listTime = (at: number) => {
  if (dayKey(at) === dayKey(new Date())) return clock(at);
  if (dayKey(at) === yesterdayKey()) return "Вчера";
  return LIST_DATE.format(new Date(at));
};

/** The separator above a day's messages. */
export const dayLabel = (at: number) => {
  if (dayKey(at) === dayKey(new Date())) return "Сегодня";
  if (dayKey(at) === yesterdayKey()) return "Вчера";
  return DAY_DATE.format(new Date(at));
};

export const duration = (seconds: number) => {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
};

export const fileSize = (bytes: number) => {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} КБ`;
  return `${MEGABYTES.format(bytes / (1024 * 1024))} МБ`;
};

const callName = (media: "audio" | "video") => (media === "video" ? "видеозвонок" : "аудиозвонок");

/** Строка о звонке: пропущенным его видит тот, кому звонили, а звонивший — вызов без ответа. */
export function callLabel(call: Extract<Message, { kind: "call" }>): string {
  const outgoing = call.from === "me";
  if (call.status === "missed") return outgoing ? "Вызов без ответа" : `Пропущенный ${callName(call.media)}`;
  if (call.status === "declined") return "Звонок отклонён";
  return `${outgoing ? "Исходящий" : "Входящий"} ${callName(call.media)}`;
}

const KIND_NAMES = {
  image: "Фото",
  video: "Видео",
  document: "Документ",
  audio: "Голосовое сообщение",
  videoNote: "Видеосообщение",
  location: "Геопозиция",
} as const;

/** A message in one line: the chat list, a quote, a pin. */
export function previewOf(message: Message): string {
  if (message.kind === "text") return message.text;
  if (message.kind === "call") return callLabel(message);
  if (message.kind === "document") return message.caption ? message.caption : message.name;
  const caption = "caption" in message ? message.caption : undefined;
  return caption ? `${KIND_NAMES[message.kind]}: ${caption}` : KIND_NAMES[message.kind];
}

// Мессенджер написан только по-русски; форма слова «сообщение» по правилам русского языка (2 сообщения, 11 сообщений).
const RUSSIAN_PLURAL = new Intl.PluralRules("ru");
const MESSAGE_FORMS: Readonly<Record<Intl.LDMLPluralRule, string>> = {
  zero: "сообщений",
  one: "сообщение",
  two: "сообщения",
  few: "сообщения",
  many: "сообщений",
  other: "сообщения",
};

export const messagesWord = (count: number) => MESSAGE_FORMS[RUSSIAN_PLURAL.select(count)];
