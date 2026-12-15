/** Событие календаря, каким его видит дневная шкала почты. */
export type DayEvent = {
  occurrence_id: string;
  title: string;
  starts_at: string;
  ends_at: string | null;
  all_day: boolean;
};

export type PlacedEvent<T extends DayEvent> = {
  event: T;
  /** Минуты от начала дня до начала и конца, обрезанные границами дня. */
  start: number;
  end: number;
  /** Колонка среди пересекающихся событий и сколько их рядом. */
  column: number;
  columns: number;
};

const DAY = 24 * 60;
const SHORTEST = 20;

export function startOfDay(day: Date): Date {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate());
}

export function addDays(day: Date, count: number): Date {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() + count);
}

/** Минуты от полуночи выбранного дня в часовом поясе браузера. */
export function minutesOfDay(day: Date, at: Date): number {
  return Math.round((at.getTime() - startOfDay(day).getTime()) / 60_000);
}

/** События на весь день — отдельно; остальные — на шкале, пересекающиеся встают рядом. */
export function layOutDay<T extends DayEvent>(
  day: Date,
  events: readonly T[],
): { allDay: T[]; timed: PlacedEvent<T>[] } {
  const allDay: T[] = [];
  const spans: { event: T; start: number; end: number }[] = [];
  for (const event of events) {
    if (event.all_day) {
      allDay.push(event);
      continue;
    }
    const start = Math.max(0, minutesOfDay(day, new Date(event.starts_at)));
    const ending = event.ends_at ? minutesOfDay(day, new Date(event.ends_at)) : start + SHORTEST;
    const end = Math.min(DAY, Math.max(ending, start + SHORTEST));
    if (start < DAY) spans.push({ event, start, end });
  }
  spans.sort((a, b) => a.start - b.start || b.end - a.end);
  return { allDay, timed: placeInColumns(spans) };
}

function placeInColumns<T extends DayEvent>(spans: { event: T; start: number; end: number }[]): PlacedEvent<T>[] {
  const placed: PlacedEvent<T>[] = [];
  let group: PlacedEvent<T>[] = [];
  let groupEnd = -1;
  const close = () => {
    const columns = Math.max(1, ...group.map((item) => item.column + 1));
    for (const item of group) item.columns = columns;
    placed.push(...group);
    group = [];
  };
  for (const span of spans) {
    if (span.start >= groupEnd && group.length > 0) close();
    const taken = new Set(group.filter((item) => item.end > span.start).map((item) => item.column));
    let column = 0;
    while (taken.has(column)) column += 1;
    group.push({ ...span, column, columns: 1 });
    groupEnd = Math.max(groupEnd, span.end);
  }
  if (group.length > 0) close();
  return placed;
}
