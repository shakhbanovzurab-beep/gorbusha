import { describe, expect, it } from "vitest";

import { cyclesOf, reachableFrom } from "./graph";
import { findGraphProblems } from "./module-graph";
import type { SourceFile } from "./source-files";

const graph = (edges: Record<string, string[]>) =>
  new Map(Object.entries(edges).map(([node, next]) => [node, new Set(next)]));
const source = (path: string, ...imports: string[]): SourceFile => ({ path, text: "", lines: 1, imports });

describe("cyclesOf", () => {
  it("finds each group of nodes that reach one another and nothing in a graph without cycles", () => {
    expect(cyclesOf(graph({ a: ["b"], b: ["c"], c: [] }))).toEqual([]);
    expect(cyclesOf(graph({ a: ["b"], b: ["c"], c: ["a", "d"], d: ["e"], e: ["d"] }))).toEqual([
      ["d", "e"],
      ["a", "b", "c"],
    ]);
  });

  it("does not take two paths to one node for a cycle", () => {
    expect(cyclesOf(graph({ a: ["b", "c"], b: ["d"], c: ["d"], d: [] }))).toEqual([]);
  });
});

describe("reachableFrom", () => {
  it("follows edges from every root", () => {
    expect([...reachableFrom(graph({ a: ["b"], b: ["a"], c: ["d"], x: [] }), ["a", "c"])]).toEqual([
      "a",
      "c",
      "b",
      "d",
    ]);
  });
});

describe("findGraphProblems", () => {
  it("reports two files that import each other, whatever the form of the path", () => {
    expect(
      findGraphProblems([
        source("src/main.tsx", "./lib/a"),
        source("src/lib/a.ts", "@/lib/b"),
        source("src/lib/b.ts", "./a"),
      ]),
    ).toEqual(["import cycle: src/lib/a.ts, src/lib/b.ts"]);
  });

  it("reports a module only its test imports, and accepts a worker and a build tool's module", () => {
    expect(
      findGraphProblems([
        source("src/main.tsx", "./lib/worklet?worker&url"),
        source("src/lib/worklet.ts"),
        source("tooling/boot.ts", "../src/lib/boot"),
        source("src/lib/boot.ts"),
        source("src/lib/lost.test.ts", "./lost"),
        source("src/lib/lost.ts"),
      ]),
    ).toEqual(["src/lib/lost.ts: is never loaded; nothing from src/main.tsx or the build reaches it"]);
  });
});
