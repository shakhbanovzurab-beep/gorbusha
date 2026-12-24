import { createMemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { inviteRoutes, redirectTarget } from "./redirects";

describe("redirectTarget", () => {
  it("keeps the source's query parameters", () => {
    expect(redirectTarget("https://x.test/app/team?from=mail", "/app/w")).toBe("/app/w?from=mail");
  });

  it("adds them to the target's own without overriding it", () => {
    expect(redirectTarget("https://x.test/admin/crm?tab=x&a=1", "/admin/dashboard?tab=crm")).toBe(
      "/admin/dashboard?tab=crm&a=1",
    );
  });
});

describe("an invitation link", () => {
  it.each([
    ["/meet/AbC_d-123456", "/app/meet/AbC_d-123456"],
    ["/j/AbC_d-123456", "/app/meet/AbC_d-123456"],
    ["/rooms/join/AbC_d-123456", "/app/meet/AbC_d-123456"],
    ["/live/AbC_d-123456", "/app/live/AbC_d-123456"],
  ])("%s opens its page in the cabinet", async (link, page) => {
    const pages = ["/app/meet/:token", "/app/live/:token"].map((path) => ({ path, Component: () => null }));
    const router = createMemoryRouter([...inviteRoutes, ...pages], { initialEntries: [link] });

    await expect.poll(() => router.state.location.pathname).toBe(page);
    router.dispose();
  });
});
