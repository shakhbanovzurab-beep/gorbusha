import { afterEach, describe, expect, it, vi } from "vitest";

import { openPage } from "./navigation.js";

const LINK = "https://gorbusha.tech/meet/AbCdEf123456";

afterEach(() => vi.unstubAllGlobals());

describe("a page opened through the service worker", () => {
  it("leaves a redirect to the browser, so the address changes with the page", async () => {
    const moved = new Response(null, { status: 302, headers: { location: "/app/meet/AbCdEf123456" } });
    const fetched = vi.fn().mockResolvedValue(moved);
    vi.stubGlobal("fetch", fetched);

    expect(await openPage(LINK, () => undefined)).toBe(moved);
    expect(fetched).toHaveBeenCalledWith(LINK, expect.objectContaining({ redirect: "manual" }));
  });

  it("shows the offline page without a network, or says so when it was never stored", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    const stored = new Response("stored");

    expect(await openPage(LINK, () => Promise.resolve(stored))).toBe(stored);
    expect((await openPage(LINK, () => undefined)).status).toBe(503);
  });
});
