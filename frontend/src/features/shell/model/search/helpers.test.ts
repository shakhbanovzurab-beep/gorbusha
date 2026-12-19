import { describe, expect, it } from "vitest";

import { bestHits, relevance } from "./helpers";
import type { GlobalHit } from "./types";

const hit = (id: string, title: string, at?: string): GlobalHit => ({
  id,
  source: "notes",
  title,
  href: `/app/notes/${id}`,
  at,
});

describe("global search ranking", () => {
  it("puts an exact title before a prefix and a substring", () => {
    const exact = hit("1", "Прайс");
    const prefix = hit("2", "Прайс на октябрь");
    const inside = hit("3", "Новый прайс");

    expect(relevance(exact, "прайс")).toBeGreaterThan(relevance(prefix, "прайс"));
    expect(relevance(prefix, "прайс")).toBeGreaterThan(relevance(inside, "прайс"));
  });

  it("prefers a newer match when the titles are equal", () => {
    const older = hit("1", "Запуск", "2026-10-01T00:00:00Z");
    const newer = hit("2", "Запуск", "2026-11-01T00:00:00Z");
    expect(relevance(newer, "запуск")).toBeGreaterThan(relevance(older, "запуск"));
  });

  it("keeps at most five hits and finds a match in a subtitle", () => {
    const hits = [
      ...Array.from({ length: 7 }, (_, index) => hit(String(index), `Прайс ${index}`)),
      { ...hit("subtitle", "Без названия"), subtitle: "Прайс на октябрь" },
    ];
    const best = bestHits(hits, "прайс");
    expect(best).toHaveLength(5);
    expect(best.every((item) => item.title.includes("Прайс") || item.subtitle?.includes("Прайс"))).toBe(true);
  });

  it("shows one representative of each family first for a broad query", () => {
    const hits = [
      ...Array.from({ length: 8 }, (_, index) =>
        Object.assign(hit(`pro-${index}`, `iPad Pro ${index}`), { family: "ipad pro" }),
      ),
      Object.assign(hit("base", "iPad 11"), { family: "ipad 11" }),
    ];
    const best = bestHits(hits, "ipad");
    expect(best).toHaveLength(5);
    expect(best.slice(0, 2).map((item) => item.family)).toEqual(["ipad pro", "ipad 11"]);
  });

  it("shows several variants of the same family for a specific query", () => {
    const hits = Array.from({ length: 8 }, (_, index) =>
      Object.assign(hit(`pro-${index}`, `iPad Pro ${index} 256Gb`), { family: "ipad pro" }),
    );
    const best = bestHits(hits, "ipad pro");
    expect(best).toHaveLength(5);
    expect(best.every((item) => item.family === "ipad pro")).toBe(true);
  });
});
