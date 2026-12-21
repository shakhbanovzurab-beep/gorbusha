import { describe, expect, it } from "vitest";

import {
  countryForCode,
  formatNational,
  isPhoneComplete,
  joinPhone,
  matchCountries,
  nationalDigits,
  phoneCountries,
  splitPhone,
} from "./phone";

describe("phone numbers", () => {
  it("keeps Russian and Kazakh numbers in the saved +7 (999) 123-45-67 shape", () => {
    expect(splitPhone("+7 (999) 123-45-67")).toEqual({ calling: "7", national: "9991234567" });
    expect(joinPhone("7", "9991234567")).toBe("+7 (999) 123-45-67");
    expect(formatNational("7", "9991")).toBe("(999) 1");
  });

  it("formats numbers of other countries by their own rules", () => {
    expect(joinPhone("375", "291234567")).toBe("+375 29 123 45 67");
    expect(splitPhone("+375 29 123 45 67")).toEqual({ calling: "375", national: "291234567" });
    expect(splitPhone("+998 90 123 45 67")?.calling).toBe("998");
    expect(splitPhone("+1 202 555 0123")?.calling).toBe("1");
  });

  it("saves an empty number as an empty string", () => {
    expect(joinPhone("375", "")).toBe("");
    expect(splitPhone("")).toBeNull();
    expect(isPhoneComplete("")).toBe(true);
  });

  it("drops the habitual 8 or 7 before a +7 number and caps the length", () => {
    expect(nationalDigits("7", "8 999 123-45-67")).toBe("9991234567");
    expect(nationalDigits("7", "+7 999 123 45 67")).toBe("9991234567");
    expect(nationalDigits("7", "99912345678")).toBe("9991234567");
    expect(nationalDigits("375", "1".repeat(20))).toHaveLength(12);
  });

  it("tells a short number from a complete one", () => {
    expect(isPhoneComplete("+7 (999) 123-45-67")).toBe(true);
    expect(isPhoneComplete("+7 (999) 123")).toBe(false);
    expect(isPhoneComplete("+375 29 123 45 67")).toBe(true);
  });

  it("keeps the chosen country while the code is its own, else reads it from the number", () => {
    expect(countryForCode({ calling: "7", national: "999" }, "KZ")).toBe("KZ");
    expect(countryForCode({ calling: "7", national: "999" }, "BY")).toBe("RU");
    expect(countryForCode({ calling: "7", national: "7011234567" }, "BY")).toBe("KZ");
    expect(countryForCode({ calling: "1", national: "2" }, "RU")).toBe("US");
    expect(countryForCode({ calling: "375", national: "" }, "RU")).toBe("BY");
  });

  it("finds countries by name, letter code or calling code", () => {
    const countries = phoneCountries("ru");
    expect(matchCountries(countries, "белар").map((country) => country.code)).toEqual(["BY"]);
    expect(matchCountries(countries, "+375").map((country) => country.code)).toEqual(["BY"]);
    expect(matchCountries(countries, "uz").map((country) => country.code)).toEqual(["UZ"]);
    expect(countries.find((country) => country.code === "RU")?.flag).toBe("🇷🇺");
  });
});
