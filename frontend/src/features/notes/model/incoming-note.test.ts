import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { callNoteArrived, callNoteExpected, expectCallNote } from "./incoming-note";

const START = new Date("2026-12-17T12:00:00Z");

describe("ожидание заметки после звонка", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(START);
    expectCallNote();
    callNoteArrived([{ startedAt: START.toISOString(), notes: "ready" }]);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("опрашивает списки, пока новая карточка не появилась", () => {
    expectCallNote();

    expect(callNoteExpected()).toBe(true);
    callNoteArrived([{ startedAt: START.toISOString(), notes: "processing" }]);
    expect(callNoteExpected()).toBe(false);
  });

  it("не принимает старую карточку за новую", () => {
    expectCallNote();

    callNoteArrived([{ startedAt: "2026-12-16T12:00:00Z", notes: "failed" }]);
    expect(callNoteExpected()).toBe(true);
  });

  it("перестаёт опрашивать по истечении двух минут", () => {
    expectCallNote();

    vi.advanceTimersByTime(120_000);
    expect(callNoteExpected()).toBe(false);
  });
});
