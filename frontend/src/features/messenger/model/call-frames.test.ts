import { beforeEach, describe, expect, it, vi } from "vitest";

import { finishCall, passToCall, ring } from "./call";
import { endingText, handleCallFrame } from "./call-frames";
import { type CallStatus, IDLE, useCallStore } from "./call-state";
import { type CallFrame, DEVICE } from "./call-transport";

vi.mock("sonner", () => ({ toast: { info: vi.fn(), error: vi.fn() } }));
vi.mock("./call", () => ({ finishCall: vi.fn(), passToCall: vi.fn(), ring: vi.fn() }));

const OWN = "a-1";
const frame = (type: string, change: Partial<CallFrame> = {}): CallFrame => ({
  type,
  call_id: "call",
  conversation_id: "c",
  from: "a-2",
  device: "their-device",
  ...change,
});
const during = (status: CallStatus) => useCallStore.setState({ ...IDLE, status, callId: "call", conversationId: "c" });

describe("call frames", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useCallStore.setState(IDLE);
  });

  it("ring for the other side's invitation, not for one's own", () => {
    handleCallFrame(frame("call.invite", { from: OWN }), OWN);
    expect(ring).not.toHaveBeenCalled();
    handleCallFrame(frame("call.invite", { from_name: "Техномир" }), OWN);
    expect(ring).toHaveBeenCalledWith(expect.anything(), "c", "Техномир");
  });

  it("stop ringing here when another device of the account answered or declined", () => {
    during("incoming");
    handleCallFrame(frame("call.answer", { from: OWN, device: "phone" }), OWN);
    handleCallFrame(frame("call.decline", { from: OWN, device: "phone" }), OWN);
    expect(finishCall).toHaveBeenCalledTimes(2);
  });

  it("ignore the echo of this device and the account's frames in a running call", () => {
    during("incoming");
    handleCallFrame(frame("call.answer", { from: OWN, device: DEVICE }), OWN);
    during("active");
    handleCallFrame(frame("call.answer", { from: OWN, device: "phone" }), OWN);
    expect(finishCall).not.toHaveBeenCalled();
    expect(passToCall).not.toHaveBeenCalled();
  });

  it("leave a running call alone when a frame is about another one", () => {
    during("active");
    handleCallFrame(frame("call.end", { call_id: "other" }), OWN);
    expect(finishCall).not.toHaveBeenCalled();
  });

  it("end the call on the server's word and on a refusal", () => {
    during("outgoing");
    handleCallFrame({ type: "call.end", call_id: "call", outcome: "missed" }, OWN);
    handleCallFrame({ type: "call.refused", call_id: "call", code: "call_crossed" }, OWN);
    expect(finishCall).toHaveBeenCalledTimes(2);
  });

  it("say the ending from this person's side", () => {
    expect(endingText("declined", true, false)).toBe("Звонок отклонён");
    expect(endingText("declined", false, false)).toBeNull();
    expect(endingText("missed", false, false)).toBe("Пропущенный звонок");
    expect(endingText("ended", false, true)).toBe("Звонок завершён");
  });
});
