import { IMask } from "react-imask";
import { describe, expect, it } from "vitest";

import { PHONE_MASK } from "@/lib/phone";

function masked(value: string) {
  const mask = IMask.createMask({ mask: PHONE_MASK, lazy: false, placeholderChar: "_" });
  mask.resolve(value);
  return mask;
}

describe("account phone mask", () => {
  it("shows the mask when the field is empty", () => {
    expect(masked("").value).toBe("+7 (___) ___-__-__");
    expect(masked("").unmaskedValue).toBe("");
  });

  it("formats new and previously saved numbers in one shape", () => {
    expect(masked("9991234567").value).toBe("+7 (999) 123-45-67");
    expect(masked("+7 900 000-00-00").value).toBe("+7 (900) 000-00-00");
  });
});
