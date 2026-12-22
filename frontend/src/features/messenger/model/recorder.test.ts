import { describe, expect, it } from "vitest";

import { Stopwatch } from "./recorder";

describe("the length of a recording", () => {
  it("does not include pauses", () => {
    let now = 1_000;
    const watch = new Stopwatch(() => now);
    watch.run();
    now += 3_000;
    watch.pause();
    now += 60_000;
    expect(watch.milliseconds).toBe(3_000);
    watch.run();
    watch.run();
    now += 2_000;
    expect(watch.milliseconds).toBe(5_000);
  });
});
