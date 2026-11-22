/** The job a person has. It also sets what they may do, so there is no separate role. */
export type JobTitle = "head" | "buyer" | "analyst" | "assistant";

export interface Employee {
  id: string;
  name: string;
  email: string;
  position: JobTitle;
  owner: boolean;
  /** The signed-in person: their position is shown but cannot be changed from the team screen. */
  you: boolean;
}

export const JOB_TITLES: JobTitle[] = ["head", "buyer", "analyst", "assistant"];

export function isJobTitle(value: string): value is JobTitle {
  return JOB_TITLES.includes(value as JobTitle);
}

export type TeamPermission = "cabinet" | "prices" | "orders" | "billing" | "team";

export const TEAM_PERMISSIONS: TeamPermission[] = ["cabinet", "prices", "orders", "billing", "team"];

/** One position and the rights the server gives it; the team screen renders this matrix. */
export interface PositionAccess {
  job_title: string;
  permissions: string[];
}
