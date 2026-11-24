import type { Chat, Message } from "../domain/types";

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
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
};

/** One-line preview for the chat list. */
export const previewOf = (message: Message | undefined) => {
  if (!message) return "Нет сообщений";
  const own = message.from === "me" ? "Вы: " : "";
  if (message.kind === "text") return `${own}${message.text}`;
  if (message.kind === "image") return `${own}Фото`;
  if (message.kind === "video") return `${own}Видео`;
  if (message.kind === "document") return `${own}Документ`;
  if (message.kind === "audio") return `${own}Голосовое сообщение`;
  if (message.kind === "videoNote") return `${own}Видеосообщение`;
  if (message.kind === "call") {
    const media = message.media === "video" ? "видеозвонок" : "аудиозвонок";
    if (message.status === "missed") return `${own}Пропущенный ${media}`;
    if (message.status === "declined") return `${own}Звонок отклонён`;
    return `${own}${media.charAt(0).toUpperCase()}${media.slice(1)}`;
  }
  return `${own}Геопозиция`;
};

export const lastMessageOf = (chat: Chat) => chat.messages.at(-1) ?? chat.lastMessage;
