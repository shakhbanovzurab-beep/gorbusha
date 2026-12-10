import { describe, expect, it } from "vitest";

import { roomHrefOf, roomPathOf } from "./start-meeting";

describe("roomHrefOf", () => {
  it("keeps a room inside the store panel", () => {
    expect(roomHrefOf("/meet/AbCdEf123456", true)).toBe("/store/meet/AbCdEf123456");
    expect(roomHrefOf("/app/meet/AbCdEf123456", true)).toBe("/store/meet/AbCdEf123456");
    expect(roomHrefOf("/meet/AbCdEf123456", false)).toBe("/app/meet/AbCdEf123456");
    expect(roomHrefOf("https://zoom.us/j/1", true)).toBe("https://zoom.us/j/1");
  });
});

describe("roomPathOf", () => {
  it("opens the invitation's room inside the cabinet", () => {
    expect(roomPathOf("https://gorbusha.tech/meet/AbCdEf123456")).toBe("/app/meet/AbCdEf123456");
  });
});
