import { describe, expect, it } from "vitest";

import { KEY_EMOJI } from "../domain/call-emoji";
import { callKeyEmoji, commitmentTo, fingerprintsOf, keepsPromise, randomHex } from "./call-key";

const sdp = (print: string) => `v=0\r\na=fingerprint:sha-256 ${print}\r\na=fingerprint:sha-256 ${print}\r\n`;
const CALLER = sdp("aa:BB:CC");
const CALLEE = sdp("11:22:33");
const SWAPPED = sdp("99:99:99");
const nonces = { callerNonce: "a1", calleeNonce: "b2" };

describe("the call's emoji key", () => {
  it("has 64 different signs", () => {
    expect(new Set(KEY_EMOJI).size).toBe(64);
    expect(KEY_EMOJI).toHaveLength(64);
  });

  it("reads the DTLS fingerprints of an SDP once", () => {
    expect(fingerprintsOf(CALLER)).toBe("sha-256 AA:BB:CC");
  });

  it("depends on both fingerprints and both numbers", async () => {
    const honest = await callKeyEmoji({ callerSdp: CALLER, calleeSdp: CALLEE, ...nonces });
    expect(honest).toHaveLength(4);
    expect(await callKeyEmoji({ callerSdp: CALLER, calleeSdp: CALLEE, ...nonces })).toEqual(honest);
    expect(await callKeyEmoji({ callerSdp: CALLER, calleeSdp: SWAPPED, ...nonces })).not.toEqual(honest);
    expect(await callKeyEmoji({ callerSdp: CALLER, calleeSdp: CALLEE, ...nonces, callerNonce: "a2" })).not.toEqual(
      honest,
    );
  });

  it("is absent without a fingerprint", async () => {
    expect(await callKeyEmoji({ callerSdp: "v=0", calleeSdp: CALLEE, ...nonces })).toBeNull();
  });

  it("catches a caller number or a caller fingerprint changed on the way", async () => {
    const nonce = randomHex(32);
    const commit = await commitmentTo(CALLER, nonce);
    expect(commit).toMatch(/^[0-9a-f]{64}$/);
    expect(await keepsPromise(commit, CALLER, nonce)).toBe(true);
    expect(await keepsPromise(commit, SWAPPED, nonce)).toBe(false);
    expect(await keepsPromise(commit, CALLER, randomHex(32))).toBe(false);
  });
});
