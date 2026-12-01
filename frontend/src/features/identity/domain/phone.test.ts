import { describe, it } from "vitest";

import { isCompletePhone } from "./phone";
import assert from "node:assert/strict";

describe("isCompletePhone", () => {
  it("accepts a complete masked number", () => {
    assert.equal(isCompletePhone("+7 (999) 123-45-67"), true);
    assert.equal(isCompletePhone("79991234567"), true);
  });

  it("refuses an unfinished or empty mask", () => {
    assert.equal(isCompletePhone(""), false);
    assert.equal(isCompletePhone("+7 (___) ___-__-__"), false);
    assert.equal(isCompletePhone("+7 (999) 123-45-6"), false);
    assert.equal(isCompletePhone("+7 (999) 999-99-99"), false);
  });
});
