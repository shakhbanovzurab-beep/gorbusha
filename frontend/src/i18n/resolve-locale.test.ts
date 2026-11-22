import { describe, it } from "vitest";

import { resolveLocale } from "./resolve-locale";
import assert from "node:assert/strict";

describe("resolveLocale", () => {
  it("shows the admin panel in Russian", () => {
    assert.equal(resolveLocale("/admin/dashboard"), "ru");
    assert.equal(resolveLocale("/admin"), "ru");
  });

  it("shows the cabinet in Russian too: there is no language choice", () => {
    assert.equal(resolveLocale("/app/notes"), "ru");
    assert.equal(resolveLocale("/app"), "ru");
    assert.equal(resolveLocale("/"), "ru");
  });
});
