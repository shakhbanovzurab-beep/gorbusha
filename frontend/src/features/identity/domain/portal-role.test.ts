import { describe, expect, it } from "vitest";

import { portalRoleOfPanel } from "./portal-role";

describe("portalRoleOfPanel", () => {
  it("names the account header of each trading panel", () => {
    expect(portalRoleOfPanel("dashboard")).toBe("supplier");
    expect(portalRoleOfPanel("store")).toBe("store");
  });

  it("sends no account header from the admin panel", () => {
    expect(portalRoleOfPanel("admin")).toBeNull();
  });
});
