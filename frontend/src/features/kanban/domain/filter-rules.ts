import { matchesSearch } from "@/lib/search/match";

import { type BoardFilter, type DueBucket, EMPTY_STATE, type NumberFilter, UNASSIGNED } from "./filter-contract";
import { daysFrom } from "./recurrence";
import type { Assignee, Card } from "./tasks-contract";
import { stopwatchBucket, timerBucket, trackingBucket } from "./time-rules";

/* Совпадает ли карточка с фильтром доски (план пакета §4.5). */

export const assigneeKey = (assignee: Assignee | null) =>
  assignee === null ? UNASSIGNED : (assignee.user_id ?? assignee.name);

/** Срок карточки по отношению к сегодняшнему дню человека; закрытая задача просроченной не бывает. */
export function dueBucket(card: Pick<Card, "due_on" | "status">, today: string): DueBucket | null {
  if (card.due_on === null) return "none";
  const days = daysFrom(today, card.due_on);
  if (days < 0) return card.status === "done" ? null : "overdue";
  if (days === 0) return "today";
  return days < 7 ? "week" : "later";
}

/** Есть ли в тексте слова запроса в любом написании. */
const contains = (text: string, part: string) => matchesSearch(part, [text]);

function numberMatches(filter: NumberFilter, value: number | undefined) {
  if (filter.mode === "empty") return value === undefined;
  if (value === undefined) return false;
  if (filter.mode === "set") return true;
  return (filter.from === null || value >= filter.from) && (filter.to === null || value <= filter.to);
}

function textOf(card: Card, stickerId: string) {
  const value = card.values[stickerId];
  return value && "text" in value ? value.text : "";
}

function stickersMatch(card: Card, filter: BoardFilter) {
  for (const [id, chosen] of Object.entries(filter.states)) {
    const value = card.values[id];
    const state = value && "state_id" in value ? value.state_id : EMPTY_STATE;
    if (chosen.length > 0 && !chosen.includes(state)) return false;
  }
  for (const [id, number] of Object.entries(filter.numbers)) {
    const value = card.values[id];
    if (!numberMatches(number, value && "number" in value ? value.number : undefined)) return false;
  }
  for (const [id, text] of Object.entries(filter.texts))
    if (text.trim() && !contains(textOf(card, id), text.trim())) return false;
  return true;
}

/** Поля времени; `now` — минута по серверу: таймер, у которого время вышло, переходит в «Время вышло». */
function timeMatches(card: Card, filter: BoardFilter, now: number) {
  if (filter.stopwatch.length > 0 && !filter.stopwatch.includes(stopwatchBucket(card.stopwatch))) return false;
  if (filter.timer.length > 0 && !filter.timer.includes(timerBucket(card.timer, now))) return false;
  return filter.tracking.length === 0 || filter.tracking.includes(trackingBucket(card.time_tracking));
}

/** Когда проверяется карточка: сегодня человека и минута по серверу. */
export type FilterMoment = { today: string; now: number };

export function cardMatches(card: Card, filter: BoardFilter, { today, now }: FilterMoment): boolean {
  if (filter.assignee.length > 0 && !filter.assignee.includes(assigneeKey(card.assignee))) return false;
  if (filter.due.length > 0) {
    const bucket = dueBucket(card, today);
    if (bucket === null || !filter.due.includes(bucket)) return false;
  }
  if (filter.priority.length > 0 && !filter.priority.includes(card.priority ?? "none")) return false;
  if (filter.repeat.length > 0 && !filter.repeat.includes(card.recurring ? "yes" : "no")) return false;
  return timeMatches(card, filter, now) && stickersMatch(card, filter);
}

/** Фильтр, который что-то отсеивает. */
export function isFiltering(filter: BoardFilter) {
  return (
    filter.assignee.length + filter.due.length + filter.priority.length + filter.repeat.length > 0 ||
    filter.stopwatch.length + filter.timer.length + filter.tracking.length > 0 ||
    Object.values(filter.states).some((chosen) => chosen.length > 0) ||
    Object.keys(filter.numbers).length > 0 ||
    Object.values(filter.texts).some((text) => text.trim() !== "")
  );
}

/** Фильтр только по полям, видимым на доске: скрытое поле теряет и свой фильтр. */
export function forVisible(filter: BoardFilter, visible: ReadonlySet<string>): BoardFilter {
  const keep = <T>(record: Record<string, T>) =>
    Object.fromEntries(Object.entries(record).filter(([id]) => visible.has(id)));
  return {
    ...filter,
    assignee: visible.has("assignee") ? filter.assignee : [],
    due: visible.has("due") ? filter.due : [],
    priority: visible.has("priority") ? filter.priority : [],
    repeat: visible.has("recurrence") ? filter.repeat : [],
    stopwatch: visible.has("stopwatch") ? filter.stopwatch : [],
    timer: visible.has("timer") ? filter.timer : [],
    tracking: visible.has("time_tracking") ? filter.tracking : [],
    states: keep(filter.states),
    numbers: keep(filter.numbers),
    texts: keep(filter.texts),
  };
}
