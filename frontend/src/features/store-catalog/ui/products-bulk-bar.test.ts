import { createElement } from "react";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ProductsBulkBar } from "./products-bulk-bar";

describe("ProductsBulkBar", () => {
  it("renders nothing without a selection", () => {
    const markup = renderToStaticMarkup(
      createElement(ProductsBulkBar, {
        count: 0,
        quantity: 1,
        onQuantityChange: vi.fn(),
        onAdd: vi.fn(),
        onClear: vi.fn(),
      }),
    );
    expect(markup).toBe("");
  });

  it("uses the shared floating selection bar and keeps the bulk order action", () => {
    const markup = renderToStaticMarkup(
      createElement(ProductsBulkBar, {
        count: 1032,
        quantity: 3,
        pending: false,
        onQuantityChange: vi.fn(),
        onAdd: vi.fn(),
        onClear: vi.fn(),
      }),
    );
    expect(markup).toContain("fixed bottom-(--panel-dock) left-1/2");
    expect(markup).toContain("Выбрано: 1\u00A0032");
    expect(markup).toContain("Количество каждой позиции:");
    expect(markup).toContain('aria-label="Количество для выбранных товаров"');
    expect(markup).toContain("Добавить выбранные");
    expect(markup).toContain('aria-label="Снять выбор"');
  });

  it("disables the controls while the bulk action is pending", () => {
    const markup = renderToStaticMarkup(
      createElement(ProductsBulkBar, {
        count: 2,
        quantity: 1,
        pending: true,
        onQuantityChange: vi.fn(),
        onAdd: vi.fn(),
        onClear: vi.fn(),
      }),
    );
    expect(markup.match(/disabled=""/g)?.length).toBe(3);
  });
});
