import { describe, expect, it } from "vitest";

import { type DayEvent, layOutDay } from "./day-timeline";

const day = new Date(2026, 11, 15);
const at = (hour: number, minute = 0) => new Date(2026, 11, 15, hour, minute).toISOString();
const event = (id: string, start: string, end: string | null, allDay = false): DayEvent => ({
  occurrence_id: id,
  title: id,
  starts_at: start,
  ends_at: end,
  all_day: allDay,
});

describe("layOutDay", () => {
  it("puts all-day events apart and overlapping ones side by side", () => {
    const { allDay, timed } = layOutDay(day, [
      event("holiday", at(0), null, true),
      event("call", at(10), at(11)),
      event("demo", at(10, 30), at(12)),
      event("lunch", at(13), at(14)),
    ]);
    expect(allDay.map((item) => item.occurrence_id)).toEqual(["holiday"]);
    expect(timed.map((item) => [item.event.occurrence_id, item.start, item.column, item.columns])).toEqual([
      ["call", 600, 0, 2],
      ["demo", 630, 1, 2],
      ["lunch", 780, 0, 1],
    ]);
  });

  it("clips an event that began yesterday and gives an endless one a short height", () => {
    const { timed } = layOutDay(day, [event("night", at(-2), at(1)), event("ping", at(9), null)]);
    expect(timed.map((item) => [item.start, item.end])).toEqual([
      [0, 60],
      [540, 560],
    ]);
  });
});
