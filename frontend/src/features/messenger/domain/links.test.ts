import { describe, expect, it } from "vitest";

import { splitLinks } from "./links";

describe("links in a message", () => {
  it("leaves plain text and other schemes alone", () => {
    expect(splitLinks("Цена 5.000 руб.")).toEqual([{ at: 0, text: "Цена 5.000 руб." }]);
    expect(splitLinks("javascript:alert(1) ftp://x.ru").some((part) => part.href)).toBe(false);
  });

  it("finds links and keeps the punctuation outside", () => {
    expect(splitLinks("Смотри https://gorbusha.tech/a?b=1, потом www.example.com.")).toEqual([
      { at: 0, text: "Смотри " },
      { at: 7, text: "https://gorbusha.tech/a?b=1", href: "https://gorbusha.tech/a?b=1" },
      { at: 34, text: ", потом " },
      { at: 42, text: "www.example.com", href: "https://www.example.com" },
      { at: 57, text: "." },
    ]);
  });

  it("keeps a bracket that belongs to the address", () => {
    expect(splitLinks("https://ru.wikipedia.org/wiki/A_(b)")).toEqual([
      { at: 0, text: "https://ru.wikipedia.org/wiki/A_(b)", href: "https://ru.wikipedia.org/wiki/A_(b)" },
    ]);
  });
});
