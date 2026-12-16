import { createElement } from "react";

import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mobile = vi.hoisted(() => ({ value: false }));

vi.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => mobile.value }));
vi.mock("@/components/ui/button", () => ({
  Button: () => createElement("button", { type: "button" }),
}));
vi.mock("./products-cards", () => ({ ProductsCards: () => createElement("div", { "data-cards": "" }) }));
vi.mock("./products-table", () => ({ ProductsTable: () => createElement("table") }));

const { ProductsResults } = await import("./products-results");

const props = {
  visible: [],
  shown: [],
  selected: new Set<string>(),
  allSelected: false,
  quantities: {},
  onToggle: vi.fn(),
  onToggleAll: vi.fn(),
  onQuantity: vi.fn(),
  onAdd: vi.fn(),
  onOpen: vi.fn(),
  onShowMore: vi.fn(),
};

beforeEach(() => {
  mobile.value = false;
});

describe("ProductsResults on narrow screens", () => {
  it("mounts only the cards and never the virtual table", () => {
    mobile.value = true;
    const markup = renderToStaticMarkup(createElement(ProductsResults, props));
    expect(markup).toContain("data-cards");
    expect(markup).not.toContain("<table");
  });

  it("mounts only the virtual table on wide screens", () => {
    const markup = renderToStaticMarkup(createElement(ProductsResults, props));
    expect(markup).toContain("<table");
    expect(markup).not.toContain("data-cards");
  });
});
