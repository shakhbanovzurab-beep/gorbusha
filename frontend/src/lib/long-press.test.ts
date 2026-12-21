import { describe, expect, it, vi } from "vitest";

import { createLongPress, LONG_PRESS_MS, type PressInput, RELEASE_CLICK_MS } from "./long-press";

const touch = (clientX: number, clientY: number, extra: Partial<PressInput> = {}): PressInput => ({
  pointerId: 1,
  pointerType: "touch",
  isPrimary: true,
  clientX,
  clientY,
  ...extra,
});

function harness(allowed = true) {
  let now = 0;
  let pending: { callback: () => void; at: number } | null = null;
  const onLongPress = vi.fn(() => allowed);
  const press = createLongPress({
    onLongPress,
    now: () => now,
    timers: {
      set(callback, delayMs) {
        pending = { callback, at: now + delayMs };
        return 1;
      },
      clear() {
        pending = null;
      },
    },
  });
  const wait = (ms: number) => {
    now += ms;
    const due = pending;
    if (due !== null && due.at <= now) {
      pending = null;
      due.callback();
    }
  };
  return { press, onLongPress, wait };
}

describe("long press", () => {
  it("opens the menu where the finger rests after half a second", () => {
    const { press, onLongPress, wait } = harness();
    press.down(touch(40, 80));
    wait(LONG_PRESS_MS - 1);
    expect(onLongPress).not.toHaveBeenCalled();
    wait(1);

    expect(onLongPress).toHaveBeenCalledWith({ x: 40, y: 80 });
  });

  it("is a plain tap when the finger lifts early", () => {
    const { press, onLongPress, wait } = harness();
    press.down(touch(40, 80));
    wait(200);
    press.up(touch(40, 80));
    wait(LONG_PRESS_MS);

    expect(onLongPress).not.toHaveBeenCalled();
    expect(press.swallowsClick()).toBe(false);
  });

  it("forgives a tremble but gives way to scrolling", () => {
    const { press, onLongPress, wait } = harness();
    press.down(touch(40, 80));
    press.move(touch(45, 84));
    wait(LONG_PRESS_MS);
    expect(onLongPress).toHaveBeenCalledTimes(1);

    press.down(touch(40, 80));
    press.move(touch(40, 120));
    wait(LONG_PRESS_MS);
    expect(onLongPress).toHaveBeenCalledTimes(1);
  });

  it("leaves the mouse to the right button and a second finger to the gesture", () => {
    const { press, onLongPress, wait } = harness();
    press.down(touch(10, 10, { pointerType: "mouse" }));
    wait(LONG_PRESS_MS);
    press.down(touch(10, 10));
    press.down(touch(60, 60, { pointerId: 2, isPrimary: false }));
    wait(LONG_PRESS_MS);
    press.down(touch(10, 10));
    press.cancel();
    wait(LONG_PRESS_MS);

    expect(onLongPress).not.toHaveBeenCalled();
  });

  it("swallows the click of the lifted finger once, and only soon after the menu opened", () => {
    const { press, wait } = harness();
    press.down(touch(40, 80));
    wait(LONG_PRESS_MS);
    expect(press.swallowsClick()).toBe(true);
    expect(press.swallowsClick()).toBe(false);

    press.down(touch(40, 80));
    wait(LONG_PRESS_MS);
    wait(RELEASE_CLICK_MS);
    expect(press.swallowsClick()).toBe(false);
  });

  it("lets the click through when the menu could not open", () => {
    const { press, onLongPress, wait } = harness(false);
    press.down(touch(40, 80));
    wait(LONG_PRESS_MS);

    expect(onLongPress).toHaveBeenCalledTimes(1);
    expect(press.swallowsClick()).toBe(false);
  });
});
