import { describe, expect, it } from "vitest";

import { isStaleChunkError } from "./stale-chunk-reload";

describe("isStaleChunkError", () => {
  it("recognises a missing chunk in Chrome, Firefox and Safari and nothing else", () => {
    const missing = [
      "Failed to fetch dynamically imported module: https://gorbusha.tech/app/assets/mail-abc.js",
      "error loading dynamically imported module: https://gorbusha.tech/app/assets/mail-abc.js",
      "Importing a module script failed.",
    ];
    expect(missing.map((message) => isStaleChunkError(new TypeError(message)))).toEqual([true, true, true]);
    expect(isStaleChunkError(new Error("Cannot read properties of undefined"))).toBe(false);
    expect(isStaleChunkError("Importing a module script failed.")).toBe(false);
  });
});
