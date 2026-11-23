export type AccountKind = "supplier" | "store";

export type AccountCreated = {
  account_id: string;
  slug: string;
  kind: AccountKind;
  name: string;
};
