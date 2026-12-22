import { describe, expect, it } from "vitest";

import { movedPlace } from "./window-place";

const area = { left: 10, top: 20, width: 400, height: 800 };
const item = { left: 110, top: 220, width: 100, height: 200 };

describe("movedPlace", () => {
  it("keeps the place of a window that has not moved", () => {
    expect(movedPlace(area, item, 0, 0)).toEqual({ x: 100 / 300, y: 200 / 600 });
  });

  it("follows the pointer in both directions", () => {
    expect(movedPlace(area, item, 50, -100)).toEqual({ x: 0.5, y: 100 / 600 });
  });

  it("stops at every edge of the area", () => {
    expect(movedPlace(area, item, -999, -999)).toEqual({ x: 0, y: 0 });
    expect(movedPlace(area, item, 999, 999)).toEqual({ x: 1, y: 1 });
  });

  it("stays at the start when the window is as large as the area", () => {
    expect(movedPlace(area, { ...item, width: 400, height: 900 }, 30, 30)).toEqual({ x: 0, y: 0 });
  });
});
