import { describe, expect, it } from "vitest";

import { nextRoleVariant, ROLE_VARIANTS, suggestionSet } from "./suggestions";

describe("Leo's ready-made questions", () => {
  it("gives a supplier and a store their own questions", () => {
    expect(suggestionSet("/app/dashboard")).toBe("supplier");
    expect(suggestionSet("/app/products")).toBe("supplier");
    expect(suggestionSet("/store/dashboard")).toBe("store");
    expect(suggestionSet("/store/orders")).toBe("store");
  });

  it("keeps a page's questions above the role's", () => {
    expect(suggestionSet("/app/calendar")).toBe("calendar");
    expect(suggestionSet("/app/kanban?board=1")).toBe("kanban");
    expect(suggestionSet("/app/meetings/42")).toBe("meetings");
    expect(suggestionSet("/app/file-manager")).toBe("fileManager");
  });

  it("falls back to the supplier's questions outside the cabinets", () => {
    expect(suggestionSet("/onboarding")).toBe("supplier");
    expect(suggestionSet("/")).toBe("supplier");
  });
});


describe("role suggestion variants", () => {
  it("cycles through every variant and starts over", () => {
    const saved: { value: string | null } = { value: null };
    const storage = {
      getItem: () => saved.value,
      setItem: (_key: string, value: string) => {
        saved.value = value;
      },
    };

    const shown = Array.from({ length: ROLE_VARIANTS + 1 }, () =>
      nextRoleVariant("supplier", storage),
    );

    expect(shown).toEqual([0, 1, 2, 0]);
  });
});
