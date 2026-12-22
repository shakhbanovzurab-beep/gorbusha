import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CallRecovery } from "./call-recovery";

describe("restoring a call", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  const watched = () => {
    const actions = { restart: vi.fn(), giveUp: vi.fn() };
    return { actions, recovery: new CallRecovery(actions) };
  };

  it("lets a short dip pass by itself", () => {
    const { actions, recovery } = watched();
    recovery.begin();
    vi.advanceTimersByTime(1_500);
    recovery.stop();
    vi.advanceTimersByTime(60_000);
    expect(actions.restart).not.toHaveBeenCalled();
    expect(actions.giveUp).not.toHaveBeenCalled();
  });

  it("keeps trying and gives up once after half a minute", () => {
    const { actions, recovery } = watched();
    recovery.begin();
    recovery.begin();
    vi.advanceTimersByTime(29_000);
    expect(actions.restart).toHaveBeenCalledTimes(6);
    vi.advanceTimersByTime(60_000);
    expect(actions.giveUp).toHaveBeenCalledOnce();
    expect(actions.restart).toHaveBeenCalledTimes(6);
  });

  it("tries at once when the network returns, but only during a break", () => {
    const { actions, recovery } = watched();
    recovery.tryNow();
    expect(actions.restart).not.toHaveBeenCalled();
    recovery.begin();
    recovery.tryNow();
    expect(actions.restart).toHaveBeenCalledOnce();
  });
});
