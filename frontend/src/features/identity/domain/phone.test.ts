import { describe, it } from "vitest";

import { formatPhone, isCompletePhone } from "./phone";
import assert from "node:assert/strict";

describe("formatPhone", () => {
  it("formats a national number and both country codes", () => {
    assert.equal(formatPhone("9991234567"), "+7(999)123-45-67");
    assert.equal(formatPhone("89991234567"), "+7(999)123-45-67");
    assert.equal(formatPhone("+7 (999) 123-45-67"), "+7(999)123-45-67");
  });

  it("keeps a partial number typeable", () => {
    assert.equal(formatPhone(""), "");
    assert.equal(formatPhone("9"), "+7(9");
    assert.equal(formatPhone("999"), "+7(999)");
    assert.equal(formatPhone("99912"), "+7(999)12");
  });
});

describe("isCompletePhone", () => {
  it("needs eleven digits and a real subscriber number", () => {
    assert.equal(isCompletePhone("+7(999)123-45-67"), true);
    assert.equal(isCompletePhone("+7(999)123-45-6"), false);
    assert.equal(isCompletePhone("+7(999)999-99-99"), false);
  });
});
