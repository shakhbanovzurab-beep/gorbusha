/** The job a person has. It also sets what they may do, so there is no separate role. */
export type JobTitle = "head" | "sales";

export interface Employee {
  id: string;
  name: string;
  email: string;
  position: JobTitle;
  /** The rights in force: the job title's defaults unless the head edited them. */
  permissions: TeamPermission[];
  owner: boolean;
  /** The signed-in person: their position is shown but cannot be changed from the team screen. */
  you: boolean;
}

export const JOB_TITLES: JobTitle[] = ["head", "sales"];

export function isJobTitle(value: string): value is JobTitle {
  return JOB_TITLES.includes(value as JobTitle);
}

/** One account holds its owner and up to this many people in total (backend `ACCOUNT_TEAM_LIMIT`). */
export const TEAM_LIMIT = 5;

export type TeamPermission = "cabinet" | "prices" | "orders" | "billing" | "team";

export const TEAM_PERMISSIONS: TeamPermission[] = ["cabinet", "prices", "orders", "billing", "team"];

export function isTeamPermission(value: string): value is TeamPermission {
  return TEAM_PERMISSIONS.some((permission) => permission === value);
}

/** One position and the rights the server gives it; the team screen renders this matrix. */
export interface PositionAccess {
  job_title: string;
  permissions: string[];
}
