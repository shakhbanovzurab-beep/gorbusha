import { describe, expect, it } from "vitest";

import { mapsLink, samePlace, tilesAround } from "./map-tiles";

const MOSCOW = { lat: 55.751244, lon: 37.618423 };

describe("tilesAround", () => {
  it("covers the whole window and puts the point in its middle", () => {
    const tiles = tilesAround(MOSCOW, { zoom: 15, width: 256, height: 144, size: 256 });
    expect(Math.min(...tiles.map((tile) => tile.left))).toBeLessThanOrEqual(0);
    expect(Math.min(...tiles.map((tile) => tile.top))).toBeLessThanOrEqual(0);
    expect(Math.max(...tiles.map((tile) => tile.left)) + 256).toBeGreaterThanOrEqual(256);
    expect(Math.max(...tiles.map((tile) => tile.top)) + 256).toBeGreaterThanOrEqual(144);
    expect(tiles.map((tile) => tile.url)).toContain("https://tile.openstreetmap.org/15/19808/10243.png");
  });

  it("goes on past the 180th meridian and never past a pole", () => {
    const edge = tilesAround({ lat: 0, lon: 179.999 }, { zoom: 3, width: 300, height: 100, size: 256 });
    expect(edge.some((tile) => tile.url.includes("/3/0/"))).toBe(true);
    const pole = tilesAround({ lat: 90, lon: 0 }, { zoom: 2, width: 100, height: 300, size: 256 });
    expect(pole.every((tile) => /\/2\/[0-3]\/[0-3]\.png$/.test(tile.url))).toBe(true);
  });
});

describe("places", () => {
  it("treats a pixel of rounding as the same place and a street away as another", () => {
    expect(samePlace(MOSCOW, { lat: MOSCOW.lat + 0.00001, lon: MOSCOW.lon })).toBe(true);
    expect(samePlace(MOSCOW, { lat: MOSCOW.lat + 0.001, lon: MOSCOW.lon })).toBe(false);
  });

  it("names the longitude first in the maps link", () => {
    expect(mapsLink(MOSCOW)).toBe("https://yandex.ru/maps/?pt=37.618423,55.751244&z=16&l=map");
  });
});
