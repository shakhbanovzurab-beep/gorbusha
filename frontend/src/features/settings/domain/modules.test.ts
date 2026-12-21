import { describe, expect, it } from "vitest";

import { DEFAULT_MODULES, modulesStorageKey, parseModules } from "./modules";

describe("module toggles", () => {
  it("keeps every module off when nothing was saved", () => {
    expect(parseModules(null)).toEqual(DEFAULT_MODULES);
    expect(parseModules("not json")).toEqual(DEFAULT_MODULES);
    expect(Object.values(DEFAULT_MODULES).some(Boolean)).toBe(false);
  });

  it("turns on only the saved modules and keeps the rest off", () => {
    const parsed = parseModules('{"mail":true,"calendar":true,"files":"yes"}');
    expect(parsed.mail).toBe(true);
    expect(parsed.calendar).toBe(true);
    expect(parsed.meetings).toBe(false);
    expect(parsed.files).toBe(false);
  });

  it("keeps the two panels apart", () => {
    expect(modulesStorageKey("dashboard")).not.toBe(modulesStorageKey("store"));
  });
});
