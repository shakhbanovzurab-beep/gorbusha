import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { type ChangeChannel, COALESCE_MS, createChangeFeed, domainsOfMessage } from "./data-changes";

function harness() {
  const applied: { domains: readonly string[]; origin: string; since: number }[] = [];
  const posted: unknown[] = [];
  let visible = true;
  let onVisible: () => void = () => undefined;
  const channel: ChangeChannel = { postMessage: (message) => posted.push(message), close: vi.fn(), onmessage: null };
  const feed = createChangeFeed({
    isVisible: () => visible,
    onVisible(listener) {
      onVisible = listener;
      return () => {
        onVisible = () => undefined;
      };
    },
    openChannel: () => channel,
    apply: (domains, origin, since) => applied.push({ domains, origin, since }),
    now: () => Date.now(),
  });
  return {
    feed,
    applied,
    posted,
    channel,
    hide: () => {
      visible = false;
    },
    show: () => {
      visible = true;
      onVisible();
    },
  };
}

describe("data change feed", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("folds the writes of one burst into one local change and tells the other tabs", () => {
    const { feed, applied, posted } = harness();
    feed.start();
    const startedAt = Date.now();
    feed.announce(["orders", "analytics"]);
    vi.advanceTimersByTime(50);
    feed.announce(["orders"]);
    expect(applied).toEqual([]);

    vi.advanceTimersByTime(COALESCE_MS);

    expect(applied).toEqual([{ domains: ["orders", "analytics"], origin: "local", since: startedAt }]);
    expect(posted).toEqual([{ domains: ["orders", "analytics"] }]);
  });

  it("applies another tab's change as a remote one and does not echo it back", () => {
    const { feed, applied, posted, channel } = harness();
    feed.start();
    channel.onmessage?.(new MessageEvent("message", { data: { domains: ["catalog"] } }));
    vi.advanceTimersByTime(COALESCE_MS);

    expect(applied.map(({ domains, origin }) => ({ domains, origin }))).toEqual([
      { domains: ["catalog"], origin: "remote" },
    ]);
    expect(posted).toEqual([]);
  });

  it("holds remote changes while the tab is hidden and applies them once it is shown", () => {
    const { feed, applied, hide, show } = harness();
    feed.start();
    hide();
    feed.receive(["orders"]);
    vi.advanceTimersByTime(COALESCE_MS);
    feed.receive(["sales"]);
    vi.advanceTimersByTime(COALESCE_MS);
    expect(applied).toEqual([]);

    show();

    expect(applied.map(({ domains, origin }) => ({ domains, origin }))).toEqual([
      { domains: ["orders", "sales"], origin: "remote" },
    ]);
  });

  it("ignores an empty change and closes the channel on stop", () => {
    const { feed, applied, channel } = harness();
    const stop = feed.start();
    feed.announce([]);
    vi.advanceTimersByTime(COALESCE_MS);
    stop();

    expect(applied).toEqual([]);
    expect(channel.close).toHaveBeenCalledTimes(1);
  });
});

describe("domainsOfMessage", () => {
  it("reads only string domains of a well-formed message", () => {
    expect(domainsOfMessage({ domains: ["orders", 1, "", "sales"] })).toEqual(["orders", "sales"]);
    expect(domainsOfMessage({ domains: "orders" })).toEqual([]);
    expect(domainsOfMessage(null)).toEqual([]);
    expect(domainsOfMessage("orders")).toEqual([]);
  });
});
