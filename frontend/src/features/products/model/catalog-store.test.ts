import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { listCatalog } from "./catalog-api";
import { useCatalogStore } from "./catalog-store";

vi.mock("./catalog-api", () => ({ listCatalog: vi.fn() }));

const listCatalogMock = vi.mocked(listCatalog);

function row(key: string): CatalogRow {
  return { product: { key } } as CatalogRow;
}

describe("the catalogue store", () => {
  beforeEach(() => {
    useCatalogStore.setState({ rows: [], loaded: false, failed: false });
    listCatalogMock.mockReset();
  });

  it("replaces rows on a repeated load instead of doubling them", async () => {
    listCatalogMock.mockImplementation(async (_limit, onPage) => {
      const page = [row("one"), row("two")];
      onPage?.(page);
      return page;
    });

    await useCatalogStore.getState().refresh();
    await useCatalogStore.getState().refresh();

    expect(useCatalogStore.getState().rows.map((item) => item.product.key)).toEqual(["one", "two"]);
  });

  it("ignores a stale slower load and appends only the latest run's pages", async () => {
    let finishFirst: (() => void) | undefined;
    const first = new Promise<void>((resolve) => {
      finishFirst = resolve;
    });
    listCatalogMock
      .mockImplementationOnce(async (_limit, onPage) => {
        await first;
        const page = [row("stale")];
        onPage?.(page);
        return page;
      })
      .mockImplementationOnce(async (_limit, onPage) => {
        onPage?.([row("fresh-one")]);
        onPage?.([row("fresh-two")]);
        return [row("fresh-one"), row("fresh-two")];
      });

    const stale = useCatalogStore.getState().refresh();
    await useCatalogStore.getState().refresh();
    finishFirst?.();
    await stale;

    expect(useCatalogStore.getState().rows.map((item) => item.product.key)).toEqual(["fresh-one", "fresh-two"]);
  });

  it("says that the first load failed instead of showing an empty catalogue", async () => {
    listCatalogMock.mockRejectedValueOnce(new Error("offline"));
    await expect(useCatalogStore.getState().load()).rejects.toThrow("offline");
    expect(useCatalogStore.getState()).toMatchObject({ loaded: false, failed: true });
    listCatalogMock.mockImplementation(async (_limit, onPage) => {
      onPage?.([row("one")]);
      return [row("one")];
    });
    await useCatalogStore.getState().refresh();
    expect(useCatalogStore.getState()).toMatchObject({ loaded: true, failed: false });
  });

  it("keeps the loaded rows when a background reading fails", async () => {
    useCatalogStore.setState({ rows: [row("one")], loaded: true });
    listCatalogMock.mockRejectedValueOnce(new Error("offline"));
    await expect(useCatalogStore.getState().sync()).rejects.toThrow("offline");
    expect(useCatalogStore.getState()).toMatchObject({ loaded: true, failed: false });
    expect(useCatalogStore.getState().rows).toHaveLength(1);
  });
});
