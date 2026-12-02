import { describe, expect, it } from "vitest";

import { notFoundHome } from "./not-found-targets";

describe("notFoundHome", () => {
  it("returns to the home of the panel the address belongs to", () => {
    expect(notFoundHome("/app/unknown")).toBe("/app/dashboard");
    expect(notFoundHome("/store/unknown")).toBe("/store/dashboard");
    expect(notFoundHome("/admin/unknown")).toBe("/admin/dashboard");
  });

  it("returns to the site root outside every panel", () => {
    expect(notFoundHome("/unknown")).toBe("/");
    expect(notFoundHome("/")).toBe("/");
  });
});
