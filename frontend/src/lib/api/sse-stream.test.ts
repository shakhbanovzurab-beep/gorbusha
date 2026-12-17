import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { listenSse, type SseStreamResponse } from "./sse-stream";

const responseOf = (status: number): Response => new Response(null, { status });

describe("listenSse", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("window", new EventTarget());
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconnects immediately when the network returns while a retry timer is pending", async () => {
    const open = vi
      .fn<(signal: AbortSignal) => Promise<SseStreamResponse>>()
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockRejectedValueOnce(new TypeError("still offline"));
    const stop = listenSse(
      open,
      () => undefined,
      () => undefined,
    );
    await vi.advanceTimersByTimeAsync(0);
    expect(open).toHaveBeenCalledTimes(1);

    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(open).toHaveBeenCalledTimes(2);
    stop();
  });

  it("aborts an active stream and reconnects at once when the network returns", async () => {
    let release: ((chunk: ReadableStreamReadResult<Uint8Array>) => void) | null = null;
    const open = vi.fn((signal: AbortSignal) => {
      const stream = new ReadableStream<Uint8Array>({
        start(controller) {
          release = (result) => {
            if (result.done) controller.close();
            else controller.enqueue(result.value);
          };
          signal.addEventListener("abort", () => controller.error(new Error("aborted")));
        },
      });
      return Promise.resolve({ data: stream, response: responseOf(200) });
    });
    const stop = listenSse(
      open,
      () => undefined,
      () => undefined,
    );
    await vi.advanceTimersByTimeAsync(0);
    expect(open).toHaveBeenCalledTimes(1);
    expect(release).not.toBeNull();

    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(open).toHaveBeenCalledTimes(2);
    stop();
  });
});
