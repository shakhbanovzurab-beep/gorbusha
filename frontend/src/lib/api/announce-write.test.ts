import { beforeEach, describe, expect, it, vi } from "vitest";

const feed = vi.hoisted(() => ({ announceChanges: vi.fn() }));
vi.mock("@/lib/data-changes", () => feed);

const { announceWrite } = await import("./announce-write");

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("announceWrite", () => {
  beforeEach(() => feed.announceChanges.mockClear());

  it("passes a write's domains to the change feed once its modules load", async () => {
    announceWrite("post", "/v1/orders/1/transition");
    await vi.waitFor(() => expect(feed.announceChanges).toHaveBeenCalledWith(["orders", "analytics"]));
  });

  it("does not load anything for a read", async () => {
    announceWrite("GET", "/v1/orders");
    await settle();
    expect(feed.announceChanges).not.toHaveBeenCalled();
  });
});
