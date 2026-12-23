import { describe, expect, it } from "vitest";

import { accountActionOf } from "./account-action";
import type { AdminUser } from "./contract";

const user = (fields: Partial<AdminUser>) => ({ state: "active", company_id: "account", ...fields }) as AdminUser;

describe("the admin's action on an account", () => {
  it("follows the account's status", () => {
    expect(accountActionOf(user({ account_status: "pending" }))).toBe("confirmPayment");
    expect(accountActionOf(user({ account_status: "active" }))).toBe("block");
    expect(accountActionOf(user({ account_status: "frozen" }))).toBe("unblock");
    expect(accountActionOf(user({ account_status: "paused" }))).toBeNull();
  });

  it("is absent for a person without an account, banned or being deleted", () => {
    expect(accountActionOf(user({ account_status: "active", company_id: undefined }))).toBeNull();
    expect(accountActionOf(user({ account_status: "pending", state: "banned" }))).toBeNull();
    expect(accountActionOf(user({ account_status: "active", state: "deleting" }))).toBeNull();
  });
});
