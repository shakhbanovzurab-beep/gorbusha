import { describe, expect, it } from "vitest";

import { deadExports, forwardedImports, wordCounts } from "./exports";
import type { SourceFile } from "./source-files";

const source = (path: string, text: string): SourceFile => ({ path, text, lines: 1, imports: [] });

describe("forwardedImports", () => {
  it("finds an imported name exported again without a from clause", () => {
    expect(forwardedImports('import { a, type B } from "./x";\n\nexport type { B };\n')).toEqual(["B"]);
    expect(forwardedImports('import { a as b } from "./x";\n\nexport { b };\n')).toEqual(["b"]);
  });

  it("accepts a list of the module's own names", () => {
    expect(forwardedImports('import { a } from "./x";\nconst own = a;\nexport { own };\n')).toEqual([]);
  });
});

describe("deadExports", () => {
  it("reports an export no other word in the code repeats, comments aside", () => {
    const file = source("a.ts", "/** `lost` is here. */\nexport const lost = 1;\nexport function used() {}\n");
    expect(deadExports(file, wordCounts([file, source("b.ts", "used(); // lost\n")]))).toEqual(["lost"]);
  });

  it("reads an export list, where the name already stands at its declaration", () => {
    const file = source("a.ts", "const lost = 1;\nconst used = 2;\nexport { lost, used };\n");
    expect(deadExports(file, wordCounts([file, source("b.ts", "used;\n")]))).toEqual(["lost"]);
  });
});
