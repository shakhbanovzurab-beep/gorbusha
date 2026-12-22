import { afterEach, describe, expect, it } from "vitest";

import { DEVICE, dropCallFrames, flushCallFrames, sendCallFrame, setCallSender } from "./call-transport";

describe("call frames while the socket reconnects", () => {
  afterEach(() => setCallSender(null));

  it("wait and leave in order, marked with this device", () => {
    let open = false;
    const sent: Record<string, unknown>[] = [];
    setCallSender((frame) => {
      if (open) sent.push(frame);
      return open;
    });
    sendCallFrame({ type: "call.answer", call_id: "1" });
    sendCallFrame({ type: "call.ice", call_id: "1" });
    open = true;
    sendCallFrame({ type: "call.ice", call_id: "1", last: true });
    expect(sent).toEqual([]);
    flushCallFrames();
    expect(sent.map((frame) => [frame.type, frame.last])).toEqual([
      ["call.answer", undefined],
      ["call.ice", undefined],
      ["call.ice", true],
    ]);
    expect(sent.every((frame) => frame.device === DEVICE)).toBe(true);
  });

  it("keep only the ending of a finished call", () => {
    const sent: unknown[] = [];
    let open = false;
    setCallSender((frame) => {
      if (open) sent.push(frame.type);
      return open;
    });
    sendCallFrame({ type: "call.ice", call_id: "1" });
    sendCallFrame({ type: "call.end", call_id: "1" });
    dropCallFrames("1");
    open = true;
    flushCallFrames();
    expect(sent).toEqual(["call.end"]);
  });
});
