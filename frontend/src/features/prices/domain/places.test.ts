import { describe, expect, it } from "vitest";

import { chipName, countryName } from "./places";

describe("offer places", () => {
  it("names countries in Russian instead of flags", () => {
    expect(countryName("JP")).toBe("Япония");
    expect(countryName("CN")).toBe("Китай");
    expect(countryName("IN")).toBe("Индия");
    expect(countryName("AE")).toBe("ОАЭ");
    expect(countryName("HK")).toContain("Гонконг");
  });

  it("names the supplier's category chips", () => {
    expect(chipName("👓")).toBe("Очки");
    expect(chipName("🎧")).toBe("Аудио");
    expect(chipName("?")).toBe("Другое");
  });
});
