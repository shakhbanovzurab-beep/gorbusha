import type { Plan, PlanId, TeamSize } from "./contract";

/** Plans arrive cheapest first, so a plan further along the list is an upgrade. */
export function isUpgrade(plans: Plan[], from: PlanId, to: PlanId) {
  return plans.findIndex((p) => p.id === to) > plans.findIndex((p) => p.id === from);
}

/** Team sizes on the sales form, as ranges of people; `max: null` is "or more". */
export const TEAM_SIZE_RANGES = {
  "1-10": { min: 1, max: 10 },
  "11-50": { min: 11, max: 50 },
  "51-200": { min: 51, max: 200 },
  "201-1000": { min: 201, max: 1000 },
  "1000+": { min: 1000, max: null },
} as const satisfies Record<TeamSize, { min: number; max: number | null }>;
