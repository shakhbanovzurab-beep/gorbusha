import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { refreshDomains } from "@/lib/resource-domains";

import { bridgeQueryDomains, liveDomains } from "./query-domains";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

function watched(client: QueryClient, key: string, domains: string[] | null) {
  const load = vi.fn(async () => key);
  const observer = new QueryObserver(client, {
    queryKey: [key],
    queryFn: load,
    staleTime: 60_000,
    ...(domains ? { meta: liveDomains(...domains) } : {}),
  });
  const stop = observer.subscribe(() => undefined);
  return { load, stop };
}

describe("query cache bridge", () => {
  let page: EventTarget & { visibilityState: string };
  let client: QueryClient;
  let unbridge: () => void;

  beforeEach(() => {
    page = Object.assign(new EventTarget(), { visibilityState: "visible" });
    vi.stubGlobal("document", page);
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    unbridge = bridgeQueryDomains(client);
  });

  afterEach(() => {
    unbridge();
    client.clear();
    vi.unstubAllGlobals();
  });

  it("re-reads shown queries of a domain changed elsewhere and leaves the rest alone", async () => {
    const orders = watched(client, "orders", ["orders"]);
    const catalog = watched(client, "catalog", ["catalog"]);
    const plain = watched(client, "plain", null);
    await settle();

    refreshDomains(["orders"], "remote");
    await settle();

    expect([orders.load.mock.calls.length, catalog.load.mock.calls.length, plain.load.mock.calls.length]).toEqual([
      2, 1, 1,
    ]);
    for (const query of [orders, catalog, plain]) query.stop();
  });

  it("does not re-read a query this tab already refreshed after its own write", async () => {
    const orders = watched(client, "orders", ["orders"]);
    await settle();

    refreshDomains(["orders"], "local", Date.now() - 1_000);
    await settle();
    expect(orders.load).toHaveBeenCalledTimes(1);

    refreshDomains(["orders"], "local", Date.now() + 1_000);
    await settle();
    expect(orders.load).toHaveBeenCalledTimes(2);
    orders.stop();
  });

  it("re-reads stale shown queries with domains when the tab is shown again", async () => {
    const orders = watched(client, "orders", ["orders"]);
    const plain = watched(client, "plain", null);
    await settle();
    await client.invalidateQueries({ refetchType: "none" });

    page.dispatchEvent(new Event("visibilitychange"));
    await settle();

    expect([orders.load.mock.calls.length, plain.load.mock.calls.length]).toEqual([2, 1]);
    orders.stop();
    plain.stop();
  });
});
