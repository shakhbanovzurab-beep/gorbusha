import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { listConversations } from "../api/messaging-api";
import { Deliveries } from "./deliveries";

vi.mock("../api/messaging-api", () => ({ listConversations: vi.fn() }));

describe("delivery receipts", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("are one per chat for a burst, with the newest number", () => {
    const send = vi.fn(() => true);
    const deliveries = new Deliveries(send);
    for (const seq of [4, 6, 5, Number.NaN]) deliveries.arrived("c", seq);
    vi.runAllTimers();
    expect(send.mock.calls).toEqual([[{ type: "delivered", conversation_id: "c", seq: 6 }]]);
  });

  it("cover what came while the device was offline, except one's own messages", async () => {
    const row = (id: string, from_me: boolean, seq: number, delivered_seq: number) => ({
      id,
      delivered_seq,
      last_message: { seq, from_me },
    });
    vi.mocked(listConversations).mockResolvedValue({
      items: [row("new", false, 9, 5), row("known", false, 5, 5), row("mine", true, 9, 5)],
    } as unknown as Awaited<ReturnType<typeof listConversations>>);
    const send = vi.fn(() => true);
    await new Deliveries(send).catchUp();
    vi.runAllTimers();
    expect(send.mock.calls).toEqual([[{ type: "delivered", conversation_id: "new", seq: 9 }]]);
  });
});
