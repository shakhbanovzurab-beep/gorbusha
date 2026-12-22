import { describe, expect, it } from "vitest";

import { getInitials } from "./utils";

describe("getInitials", () => {
  it("takes the first letters of two words, so a long company name fits the avatar", () => {
    expect(getInitials("Анна Ли")).toBe("АЛ");
    expect(getInitials("Торговый дом Электроника Северо Запад")).toBe("ТД");
  });

  it("keeps a single word to one letter", () => {
    expect(getInitials("ТехноКит")).toBe("Т");
  });
});
