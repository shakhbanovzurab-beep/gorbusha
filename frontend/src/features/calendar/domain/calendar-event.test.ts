import { describe, expect, it } from "vitest";

import { type CalendarEvent, onSeries } from "./calendar-event";

const at = (day: number, hour: number, minute = 0) => new Date(2026, 11, day, hour, minute);
const event = (day: number): CalendarEvent => ({
  id: `e:${day}`,
  seriesId: "e",
  title: "Созвон",
  description: "",
  start: at(day, 10),
  end: at(day, 11),
  priority: "none",
  reminders: [],
  recurrence: { frequency: "weekly", interval: 1 },
});

describe("a change of one shown occurrence", () => {
  const [stored, shown] = [event(1), event(22)];

  it("keeps the series' first day when only the title changes", () => {
    const draft = onSeries({ ...shown, title: "Поставка" }, shown, stored);
    expect([draft.title, draft.start, draft.end]).toEqual(["Поставка", at(1, 10), at(1, 11)]);
  });

  it("moves the whole series by the same days and to the same time", () => {
    const draft = onSeries({ ...shown, start: at(23, 15, 30), end: at(23, 17) }, shown, stored);
    expect([draft.start, draft.end]).toEqual([at(2, 15, 30), at(2, 17)]);
  });

  it("stays on the shown day once it no longer repeats", () => {
    const draft = onSeries({ ...shown, recurrence: null }, shown, stored);
    expect(draft.start).toEqual(at(22, 10));
  });
});
