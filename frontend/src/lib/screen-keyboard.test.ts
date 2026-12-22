import { describe, expect, it } from "vitest";

import { keyboardOf } from "./screen-keyboard";

describe("keyboardOf", () => {
  it("is closed while the whole window is visible", () => {
    expect(keyboardOf({ windowHeight: 844, tallest: 844, visibleHeight: 844, visibleTop: 0 })).toEqual({
      open: false,
      inset: 0,
    });
  });

  it("does not take a browser toolbar for a keyboard", () => {
    expect(keyboardOf({ windowHeight: 760, tallest: 844, visibleHeight: 760, visibleTop: 0 }).open).toBe(false);
  });

  it("measures the part covered by an overlaying keyboard (iOS)", () => {
    expect(keyboardOf({ windowHeight: 844, tallest: 844, visibleHeight: 508, visibleTop: 0 })).toEqual({
      open: true,
      inset: 336,
    });
    // iOS сдвинула видимую часть к полю: снизу закрыто меньше.
    expect(keyboardOf({ windowHeight: 844, tallest: 844, visibleHeight: 508, visibleTop: 100 }).inset).toBe(236);
  });

  it("has nothing to cover when the window itself shrinks (Android)", () => {
    expect(keyboardOf({ windowHeight: 500, tallest: 844, visibleHeight: 500, visibleTop: 0 })).toEqual({
      open: true,
      inset: 0,
    });
  });
});
