import { afterEach, describe, expect, it, vi } from "vitest";

import { calendarApi, type EventRow } from "../api/calendar-api";
import { changeEvent } from "./change-event";
import { copyOf, draftOf, eventOf } from "./event-map";

const row = (patch: Partial<EventRow> = {}): EventRow => ({
  id: "e-1",
  occurrence_id: "e-1",
  series_id: null,
  title: "Созвон",
  description: "",
  starts_at: "2026-12-25T10:00:00.000Z",
  ends_at: "2026-12-25T11:00:00.000Z",
  all_day: false,
  display: "auto",
  group_id: null,
  color: null,
  category_id: null,
  category_name: null,
  category_color: null,
  priority: "none",
  reminders: [],
  recurrence: null,
  linked_type: "room",
  linked_id: "r-1",
  link: null,
  created_at: "2026-12-24T10:00:00Z",
  updated_at: "2026-12-24T10:00:00Z",
  ...patch,
});

describe("changing an event", () => {
  afterEach(() => vi.restoreAllMocks());

  it("updates a single event under its own id and never creates another", async () => {
    const update = vi.spyOn(calendarApi, "update").mockResolvedValue(row());
    const create = vi.spyOn(calendarApi, "create").mockResolvedValue(row());
    const event = eventOf(row());

    await changeEvent(event, { ...draftOf(event), title: "Поставка", start: new Date("2026-12-26T12:00:00Z") });

    expect(create).not.toHaveBeenCalled();
    expect(update).toHaveBeenCalledExactlyOnceWith(
      "e-1",
      expect.objectContaining({
        title: "Поставка",
        starts_at: "2026-12-26T12:00:00.000Z",
        linked_type: "room",
        linked_id: "r-1",
      }),
    );
  });

  it("renames a series from a later occurrence without moving its beginning", async () => {
    const recurrence = { frequency: "weekly", interval: 1, until: null, count: null };
    const update = vi.spyOn(calendarApi, "update").mockResolvedValue(row());
    vi.spyOn(calendarApi, "get").mockResolvedValue(row({ recurrence }));
    const shown = eventOf(
      row({ recurrence, series_id: "e-1", occurrence_id: "e-1:2", starts_at: "2027-01-08T10:00:00.000Z" }),
    );
    // Карточка события дочитывает его целиком: ответ — сама серия, без series_id.
    const opened = eventOf(row({ recurrence }), shown);

    await changeEvent(opened, { ...draftOf(opened), title: "Планёрка" });

    expect(update).toHaveBeenCalledExactlyOnceWith(
      "e-1",
      expect.objectContaining({ title: "Планёрка", starts_at: "2026-12-25T10:00:00.000Z" }),
    );
  });

  it("gives a copied meeting a room of its own", () => {
    expect(copyOf(eventOf(row()))).toMatchObject({ linkedType: "room", linkedId: null });
    expect(copyOf(eventOf(row({ linked_type: "task" })))).toMatchObject({ linkedType: "task", linkedId: "r-1" });
  });
});
