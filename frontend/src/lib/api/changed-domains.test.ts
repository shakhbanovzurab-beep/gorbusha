import { describe, expect, it } from "vitest";

import { changedDomains } from "./changed-domains";

describe("changedDomains", () => {
  it("names the domains a successful write changes", () => {
    expect(changedDomains("POST", "/v1/orders/42/transition")).toEqual(["orders", "analytics"]);
    expect(changedDomains("POST", "/v1/drafts/7/send")).toEqual(["orders", "analytics"]);
    expect(changedDomains("PATCH", "/v1/sales/3/status")).toEqual(["sales", "inventory", "analytics"]);
    expect(changedDomains("PATCH", "/v1/catalog/offers/9")).toEqual(["catalog", "analytics"]);
    expect(changedDomains("PUT", "/v1/store/markup")).toEqual(["catalog", "inventory", "sales", "analytics"]);
    expect(changedDomains("DELETE", "/v1/store/products/5")).toEqual(["inventory", "sales", "analytics"]);
    expect(changedDomains("POST", "/v1/conversations/1/read")).toEqual(["messages"]);
    expect(changedDomains("patch", "/v1/boards/1/cards/2/")).toEqual(["tasks"]);
  });

  it("maps admin writes to the admin screens they change", () => {
    expect(changedDomains("POST", "/v1/admin/users/1/block")).toEqual(["admin-users", "analytics"]);
    expect(changedDomains("POST", "/v1/admin/accounts")).toEqual(["admin-users", "analytics"]);
    expect(changedDomains("PATCH", "/v1/admin/support/conversations/1")).toEqual(["admin-support", "support"]);
    expect(changedDomains("DELETE", "/v1/admin/promo-codes/1")).toEqual(["admin-plans"]);
    expect(changedDomains("PUT", "/v1/admin/ai-models/defaults/chat")).toEqual(["admin-ai-models"]);
  });

  it("ignores reads, searches through POST, exports and document links", () => {
    expect(changedDomains("GET", "/v1/orders")).toEqual([]);
    expect(changedDomains("POST", "/v1/catalog/query")).toEqual([]);
    expect(changedDomains("POST", "/v1/store/query")).toEqual([]);
    expect(changedDomains("POST", "/v1/catalog/exports")).toEqual([]);
    expect(changedDomains("POST", "/v1/catalog/export/pdf")).toEqual([]);
    expect(changedDomains("POST", "/v1/orders/1/invoice/link")).toEqual([]);
    expect(changedDomains("POST", "/v1/files/share/abc/download")).toEqual([]);
  });

  it("stays quiet for frequent service writes and sign-in", () => {
    expect(changedDomains("PUT", "/v1/me/sessions/1/note/draft")).toEqual([]);
    expect(changedDomains("PUT", "/v1/me/sessions/1/audio/2/part/3")).toEqual([]);
    expect(changedDomains("PUT", "/v1/whiteboards/1/scene")).toEqual([]);
    expect(changedDomains("PUT", "/v1/mail/drafts/1")).toEqual([]);
    expect(changedDomains("POST", "/v1/meetings/live/token/chat")).toEqual([]);
    expect(changedDomains("POST", "/v1/tasks/1/stopwatch/start")).toEqual([]);
    expect(changedDomains("POST", "/v1/auth/refresh")).toEqual([]);
    expect(changedDomains("POST", "/v1/ws/tickets")).toEqual([]);
    expect(changedDomains("POST", "/v1/agent/threads/1/turns")).toEqual([]);
    expect(changedDomains("POST", "/v1/admin/session")).toEqual([]);
  });

  it("keeps Leo memory writes in the memory domain", () => {
    expect(changedDomains("POST", "/v1/agent/memory/1/accept")).toEqual(["memory"]);
  });
});
