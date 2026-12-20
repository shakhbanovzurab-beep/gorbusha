import { describe, expect, it } from "vitest";

import { decodeVapidPublicKey, isSafeNotificationPath, pushStateOf } from "./push";

describe("push notification rules", () => {
  it("accepts only cabinet paths of this origin", () => {
    expect(isSafeNotificationPath("/app/orders?status=new")).toBe(true);
    expect(isSafeNotificationPath("/store/support")).toBe(true);
    expect(isSafeNotificationPath("/admin/dashboard")).toBe(true);
    for (const value of [
      "https://evil.example/app/orders",
      "//evil.example/app",
      "/app/../secret",
      "/app/orders#frag",
      "/other/orders",
      "/app/%2e%2e/secret",
      "",
    ]) {
      expect(isSafeNotificationPath(value), value).toBe(false);
    }
  });

  it("decodes a base64url VAPID key", () => {
    const bytes = decodeVapidPublicKey("AQID_w");
    expect([...bytes]).toEqual([1, 2, 3, 255]);
    expect(() => decodeVapidPublicKey("bad key!")).toThrow();
  });

  it("derives the status from browser and server facts", () => {
    const base = {
      supported: true,
      permission: "default" as const,
      subscribed: false,
      serverEnabled: true,
      publicKey: "key",
    };
    expect(pushStateOf({ ...base, supported: false })).toBe("unsupported");
    expect(pushStateOf({ ...base, serverEnabled: false })).toBe("unconfigured");
    expect(pushStateOf({ ...base, permission: "denied" })).toBe("denied");
    expect(pushStateOf(base)).toBe("available");
    expect(pushStateOf({ ...base, permission: "granted", subscribed: true })).toBe("subscribed");
    expect(pushStateOf({ ...base, permission: "granted", subscribed: false })).toBe("available");
  });
});
