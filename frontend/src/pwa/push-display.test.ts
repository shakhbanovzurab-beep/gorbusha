import { describe, expect, it } from "vitest";

import { foregroundWindow, notificationOptions } from "./push-display.js";

const payload = (tag: string) => ({
  title: "Gorbusha",
  body: "Text",
  url: "/store/messages",
  tag,
  category: "messages",
});
const window = (focused: boolean, visibilityState = "visible") => ({ focused, visibilityState });

describe("foregroundWindow", () => {
  it("hands a push to a toast only in the focused window", () => {
    const focused = window(true);
    expect(foregroundWindow([window(false), focused], payload("message"))).toBe(focused);
  });

  it("leaves a visible but unfocused window to the system notification", () => {
    expect(foregroundWindow([window(false), window(false, "hidden")], payload("message"))).toBeNull();
  });

  it("always shows the test as a system notification, even with the cabinet focused", () => {
    expect(foregroundWindow([window(true)], payload("push-test"))).toBeNull();
  });
});

describe("notificationOptions", () => {
  const assets = { icon: "/app/icon-192.png", badge: "/app/badge-72.png" };

  it("alerts again when it replaces a notification of the same tag", () => {
    expect(notificationOptions(payload("message"), assets)).toMatchObject({ tag: "message", renotify: true });
  });

  it("asks for no renotify without a tag, which the browser would reject", () => {
    expect(notificationOptions(payload(""), assets)).toMatchObject({ tag: undefined, renotify: false });
  });

  it("carries the path and category for the click", () => {
    expect(notificationOptions(payload("message"), assets).data).toEqual({
      url: "/store/messages",
      category: "messages",
    });
  });
});
