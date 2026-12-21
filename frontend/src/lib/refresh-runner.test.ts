import { describe, expect, it, vi } from "vitest";

import { createRefreshRunner, REFRESH_GAP_MS } from "./refresh-runner";

function deferred() {
  let resolve: () => void = () => undefined;
  const promise = new Promise<void>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("refresh runner", () => {
  it("folds the focus and visibility pair into one read", async () => {
    const refresh = vi.fn(async () => undefined);
    let now = 1_000;
    const runner = createRefreshRunner(refresh, () => now);

    runner.run();
    runner.run();
    await settle();
    now += REFRESH_GAP_MS + 1;
    runner.run();
    await settle();

    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("reads once more after a change that came during a read", async () => {
    const first = deferred();
    const refresh = vi.fn().mockReturnValueOnce(first.promise).mockResolvedValue(undefined);
    let now = 1_000;
    const runner = createRefreshRunner(refresh, () => now);

    runner.run();
    await settle();
    now += REFRESH_GAP_MS + 1;
    runner.run();
    runner.run();
    expect(refresh).toHaveBeenCalledTimes(1);
    first.resolve();
    await settle();
    await settle();

    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("skips a timer tick while a read is running and survives a failed read", async () => {
    const first = deferred();
    const refresh = vi.fn().mockReturnValueOnce(first.promise).mockRejectedValue(new Error("offline"));
    const runner = createRefreshRunner(refresh, () => 0);

    runner.tick();
    await settle();
    runner.tick();
    expect(refresh).toHaveBeenCalledTimes(1);
    first.resolve();
    await settle();
    runner.tick();
    await settle();
    runner.tick();
    await settle();

    expect(refresh).toHaveBeenCalledTimes(3);
  });

  it("does nothing once stopped", async () => {
    const refresh = vi.fn(async () => undefined);
    const runner = createRefreshRunner(refresh);
    runner.stop();
    runner.run();
    runner.tick();
    await settle();

    expect(refresh).not.toHaveBeenCalled();
  });
});
