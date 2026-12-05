import { describe, expect, it } from "vitest";

import { ALL_MODULES_ENABLED, modulesStorageKey, parseModules } from "./modules";

describe("module toggles", () => {
  it("keeps every module on when nothing was saved", () => {
    expect(parseModules(null)).toEqual(ALL_MODULES_ENABLED);
    expect(parseModules("not json")).toEqual(ALL_MODULES_ENABLED);
  });

  it("turns off only the saved module and keeps the rest on", () => {
    const parsed = parseModules('{"mail":false,"calendar":false}');
    expect(parsed.mail).toBe(false);
    expect(parsed.calendar).toBe(false);
    expect(parsed.meetings).toBe(true);
    expect(parsed.files).toBe(true);
  });

  it("keeps the two panels apart", () => {
    expect(modulesStorageKey("dashboard")).not.toBe(modulesStorageKey("store"));
  });
});
