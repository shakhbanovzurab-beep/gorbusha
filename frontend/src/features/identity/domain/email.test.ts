import { describe, it } from "vitest";

import { isValidEmail } from "./email";
import assert from "node:assert/strict";

describe("isValidEmail", () => {
  it("accepts ordinary and Unicode addresses", () => {
    for (const email of ["anna@example.com", "a.b+tag@sub.example.co.uk", "иван@почта.рф", "x@example.xn--p1ai"])
      assert.equal(isValidEmail(email), true, email);
  });

  it("refuses broken addresses", () => {
    for (const email of [
      "",
      "no-at.example.com",
      "a@b",
      "@example.com",
      "a@",
      "a@@example.com",
      "a..b@example.com",
      ".a@example.com",
      "a.@example.com",
      "a@-example.com",
      "a@example-.com",
      "a@example..com",
      "a b@example.com",
      `${"a".repeat(65)}@example.com`,
    ])
      assert.equal(isValidEmail(email), false, email);
  });
});
