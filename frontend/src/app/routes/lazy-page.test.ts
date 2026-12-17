import type { LoaderFunction, LoaderFunctionArgs, RouteObject } from "react-router";
import { describe, expect, it } from "vitest";

import { pageWithData } from "./lazy-page";
import { storePanelRoutes } from "./store-panel";
import { userPanelRoutes } from "./user-panel";

function conflicts(routes: RouteObject[], base = ""): string[] {
  return routes.flatMap((route) => {
    const path = route.path?.startsWith("/") ? route.path : `${base}/${route.path ?? ""}`.replace(/\/$/, "");
    const lazyObject = typeof route.lazy === "object" && route.lazy !== null ? route.lazy : null;
    const own = route.loader !== undefined && lazyObject !== null && "loader" in lazyObject ? [path || "/"] : [];
    return [...own, ...conflicts(route.children ?? [], path)];
  });
}

type LazyData = { loader: () => Promise<LoaderFunction> };

async function loaderOf(route: Pick<RouteObject, "lazy">): Promise<LoaderFunction> {
  const lazy = route.lazy as LazyData | undefined;
  if (lazy === undefined) throw new Error("lazy object expected");
  return lazy.loader();
}

describe("pageWithData", () => {
  it("runs the route guard before the note loader", async () => {
    const calls: string[] = [];
    const guard = async () => {
      calls.push("guard");
      return null;
    };
    const loader = async () => {
      calls.push("loader");
      return { id: "m-1" };
    };
    const route = pageWithData(
      async () => ({ loader }),
      async () => ({ Component: () => null }),
      guard,
    );
    const lazyLoader = await loaderOf(route);

    await expect(lazyLoader({} as LoaderFunctionArgs)).resolves.toEqual({ id: "m-1" });
    expect(calls).toEqual(["guard", "loader"]);
  });

  it("stops at a guard redirect without calling the loader", async () => {
    const refused = new Response(null, { status: 302 });
    const guard = async () => {
      throw refused;
    };
    let called = false;
    const loader = async () => {
      called = true;
      return null;
    };
    const route = pageWithData(
      async () => ({ loader }),
      async () => ({ Component: () => null }),
      guard,
    );
    const lazyLoader = await loaderOf(route);

    await expect(lazyLoader({} as LoaderFunctionArgs)).rejects.toBe(refused);
    expect(called).toBe(false);
  });

  it("treats an empty guard result as a pass", async () => {
    const guard = async () => undefined;
    const loader = async () => ({ id: "m-2" });
    const route = pageWithData(
      async () => ({ loader }),
      async () => ({ Component: () => null }),
      guard,
    );
    const lazyLoader = await loaderOf(route);

    await expect(lazyLoader({} as LoaderFunctionArgs)).resolves.toEqual({ id: "m-2" });
  });
});

describe("cabinet routes", () => {
  it("never combine a static loader with a lazy data loader", () => {
    expect(conflicts([...userPanelRoutes, ...storePanelRoutes])).toEqual([]);
  });
});
