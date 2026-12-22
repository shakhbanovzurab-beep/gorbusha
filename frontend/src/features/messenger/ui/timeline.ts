import type { Message } from "../domain/types";
import { dayLabel } from "./format";

export interface TimelineRow {
  message: Message;
  /** Сообщение другого автора, чем предыдущее: между ними больше воздуха. */
  newAuthor: boolean;
  /** Над этим сообщением стоит черта «Новые сообщения». */
  divider: boolean;
}

export interface TimelineDay {
  label: string;
  rows: TimelineRow[];
}

/** Лента по дням: подписи дней липнут к верху своего дня, черта непрочитанного одна на всю ленту. */
export function timelineOf(messages: readonly Message[], dividerSeq: number | null): TimelineDay[] {
  const days: TimelineDay[] = [];
  let previous: Message | undefined;
  let marked = dividerSeq === null;
  for (const message of messages) {
    const divider = !marked && message.from === "them" && message.seq !== undefined && message.seq > (dividerSeq ?? 0);
    marked ||= divider;
    const label = dayLabel(message.at);
    const row = { message, newAuthor: previous !== undefined && previous.from !== message.from, divider };
    const day = days.at(-1);
    if (day?.label === label) day.rows.push(row);
    else days.push({ label, rows: [row] });
    previous = message;
  }
  return days;
}

/** Ключ строки не меняется, когда неотправленное сообщение получает номер сервера: пузырь не мигает. */
export const rowKey = (message: Message) => `${message.from}:${message.clientId ?? message.id}`;
