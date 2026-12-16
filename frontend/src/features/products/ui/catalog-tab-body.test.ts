import { createElement } from "react";

import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mobile = vi.hoisted(() => ({ value: false }));

vi.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => mobile.value }));
vi.mock("./catalog-cards", () => ({ CatalogCards: () => createElement("div", { "data-cards": "" }) }));
vi.mock("./catalog-table", () => ({ CatalogTable: () => createElement("table") }));
vi.mock("./catalog-empty", () => ({ CatalogNoMatches: () => null }));
vi.mock("./catalog-excel", () => ({ CatalogExcel: () => null }));

const { CatalogTabBody } = await import("./catalog-tab-body");

const row = {};
const props = {
  filtered: [row],
  visible: [row],
  mode: "table" as const,
  selected: new Set<string>(),
  allSelected: false,
  onToggleAll: vi.fn(),
  onToggle: vi.fn(),
  columns: { offers: true, stock: true, sku: true, updated: true },
  onOpen: vi.fn(),
  onResetFilters: vi.fn(),
  onRowUpdated: vi.fn(),
};

beforeEach(() => {
  mobile.value = false;
});

describe("CatalogTabBody on narrow screens", () => {
  it("mounts only the cards and never the virtual table", () => {
    mobile.value = true;
    const markup = renderToStaticMarkup(createElement(CatalogTabBody, props as never));
    expect(markup).toContain("data-cards");
    expect(markup).not.toContain("<table");
  });

  it("mounts only the virtual table on wide screens", () => {
    const markup = renderToStaticMarkup(createElement(CatalogTabBody, props as never));
    expect(markup).toContain("<table");
    expect(markup).not.toContain("data-cards");
  });
});
