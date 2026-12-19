import { describe, expect, it } from "vitest";

import { adminSources } from "./admin-sources";
import { appCommerceSources, storeCommerceSources } from "./commerce-sources";
import { workSources } from "./work-sources";

const ids = (sources: { id: string }[]) => new Set(sources.map((source) => source.id));

describe("global search sources", () => {
  it("covers every store section in one fan-out", () => {
    const store = ids([...workSources("store"), ...storeCommerceSources()]);
    expect(store).toEqual(
      new Set([
        "notes",
        "tasks",
        "files",
        "mail",
        "calendar",
        "messages",
        "meetings",
        "whiteboards",
        "support",
        "products",
        "inventory",
        "orders",
        "sales",
        "suppliers",
      ]),
    );
  });

  it("covers every /app section", () => {
    const app = ids([...workSources("dashboard"), ...appCommerceSources()]);
    expect(app).toEqual(
      new Set([
        "notes",
        "tasks",
        "files",
        "mail",
        "calendar",
        "messages",
        "meetings",
        "whiteboards",
        "support",
        "products",
        "orders",
        "stores",
      ]),
    );
  });

  it("covers every /admin section", () => {
    expect(ids(adminSources())).toEqual(
      new Set(["dashboard", "users", "support", "complaints", "plans", "models", "livekit"]),
    );
  });
});
