import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { readPortalAccess } from "../api/portal-api";
import { portalAccess, setPortalAccess } from "./portal-access-store";
import { loadPortalAccess } from "./portal-session";
import { accessToken } from "./session";

vi.mock("../api/portal-api", () => ({
  readPortalAccess: vi.fn(),
  signInWithPassword: vi.fn(),
}));

vi.mock("./session", () => ({
  accessToken: vi.fn(),
  signedIn: vi.fn(),
  startSession: vi.fn(),
}));

const read = vi.mocked(readPortalAccess);
const token = vi.mocked(accessToken);
const access = { role: "store" as const, roles: ["store" as const], home: "/store/dashboard" };

describe("portal access", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setPortalAccess(null);
  });

  it("keeps the server's roles and reuses them until forced", async () => {
    token.mockReturnValue("access-token");
    read.mockResolvedValue(access);
    expect(await loadPortalAccess()).toEqual(access);
    expect(await loadPortalAccess()).toEqual(access);
    expect(read).toHaveBeenCalledTimes(1);
  });

  it("treats 401 and 403 as signed out", async () => {
    token.mockReturnValue("access-token");
    for (const status of [401, 403]) {
      read.mockRejectedValueOnce(new ApiError("denied", status));
      expect(await loadPortalAccess(true)).toBeNull();
      expect(portalAccess()).toBeNull();
    }
  });

  it("fails closed instead of granting both panels when the role route breaks", async () => {
    token.mockReturnValue("access-token");
    read.mockRejectedValueOnce(new ApiError("server error", 500));
    await expect(loadPortalAccess(true)).rejects.toMatchObject({ status: 500 });
    expect(portalAccess()).toBeNull();

    read.mockRejectedValueOnce(new TypeError("network down"));
    await expect(loadPortalAccess(true)).rejects.toBeInstanceOf(TypeError);
    expect(portalAccess()).toBeNull();
  });
});
