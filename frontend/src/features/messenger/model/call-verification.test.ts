import { describe, expect, it } from "vitest";

import { callKeyEmoji, fingerprintsOf } from "./call-verification";

const CALLER = "v=0\r\na=fingerprint:sha-256 AA:BB:CC\r\na=setup:actpass\r\n";
const CALLEE = "v=0\r\na=fingerprint:sha-256 11:22:33\r\na=setup:active\r\n";
const SWAPPED = "v=0\r\na=fingerprint:sha-256 99:99:99\r\na=setup:active\r\n";

describe("the call's emoji key", () => {
  it("reads the DTLS fingerprints of an SDP", () => {
    expect(fingerprintsOf(CALLER)).toEqual(["sha-256 AA:BB:CC"]);
  });

  it("is the same on both sides of an honest call", async () => {
    const caller = await callKeyEmoji(CALLER, CALLEE);
    const callee = await callKeyEmoji(CALLEE, CALLER);
    expect(caller).toHaveLength(4);
    expect(callee).toEqual(caller);
  });

  it("differs when a relay swapped a fingerprint", async () => {
    const caller = await callKeyEmoji(CALLER, SWAPPED);
    const callee = await callKeyEmoji(CALLEE, CALLER);
    expect(caller).not.toEqual(callee);
  });

  it("is absent without a fingerprint", async () => {
    expect(await callKeyEmoji("v=0", CALLEE)).toBeNull();
  });
});
