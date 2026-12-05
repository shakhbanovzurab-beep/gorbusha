/** Self-service onboarding opens a shop; a supplier account is created by the operator. */
export type AccountKind = "store";

export type AccountCreated = {
  account_id: string;
  slug: string;
  kind: AccountKind;
  name: string;
};
