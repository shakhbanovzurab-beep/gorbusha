import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DOUBLE_PRESS_MS, DoublePress } from "./double-press";

describe("one press or two", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  const pressed = (...pauses: number[]) => {
    const [press, once, twice] = [new DoublePress(), vi.fn(), vi.fn()];
    press.press(once, twice);
    for (const pause of pauses) {
      vi.advanceTimersByTime(pause);
      press.press(once, twice);
    }
    return { press, once, twice };
  };

  it("acts on a single press only when no second one follows", () => {
    const { once, twice } = pressed();
    expect(once).not.toHaveBeenCalled();
    vi.advanceTimersByTime(DOUBLE_PRESS_MS);
    expect(once).toHaveBeenCalledOnce();
    expect(twice).not.toHaveBeenCalled();
  });

  it("a double press never counts as a single one", () => {
    const { once, twice } = pressed(120);
    vi.runAllTimers();
    expect(twice).toHaveBeenCalledOnce();
    expect(once).not.toHaveBeenCalled();
  });

  it("forgets a press when the button goes away", () => {
    const { press, once } = pressed();
    press.forget();
    vi.runAllTimers();
    expect(once).not.toHaveBeenCalled();
  });
});
