import type { LeoMessage, LeoStep } from "./types";

// Short steps are noise; only steps that took noticeable time show their duration.
export const MIN_VISIBLE_DURATION_MS = 1000;

// Technical steps the person does not need to see: reading a kept result and loading more
// tools are how the agent works, not a stage of the answer.
const HIDDEN_STEP_ACTIONS = new Set(["core.read_result", "core.load_toolset"]);

/** Consecutive steps with the same visible label as one stage, so tools do not flood the feed. */
export type StepGroup = {
  key: string;
  action: string;
  label: string;
  detail?: string;
  status: LeoStep["status"];
  durationMs?: number;
  count: number;
};

export function groupSteps(steps: readonly LeoStep[], labelOf: (step: LeoStep) => string): StepGroup[] {
  const groups: StepGroup[] = [];
  for (const step of steps) {
    if (HIDDEN_STEP_ACTIONS.has(step.action)) continue;
    const label = labelOf(step);
    const previous = groups.at(-1);
    if (previous?.label === label && previous.action === step.action && previous.detail === step.detail) {
      previous.count += 1;
      previous.status = step.status;
      previous.detail = step.detail ?? previous.detail;
      previous.durationMs = (previous.durationMs ?? 0) + (step.durationMs ?? 0);
      continue;
    }
    groups.push({
      key: step.id,
      action: step.action,
      label,
      detail: step.detail,
      status: step.status,
      durationMs: step.durationMs,
      count: 1,
    });
  }
  return groups;
}

/** The one line shown above a reply's steps, as data: what Leo is doing now, or how the reply ended. */
export type StepsSummary =
  | { kind: "running"; action: string }
  | { kind: "starting" }
  | { kind: "stopped"; ms: number }
  | { kind: "error" }
  | { kind: "done"; ms: number };

export function getStepsSummary(message: LeoMessage, steps: LeoStep[]): StepsSummary {
  const ms = message.durationMs ?? steps.reduce((sum, step) => sum + (step.durationMs ?? 0), 0);
  switch (message.status) {
    case "streaming": {
      const current = steps.findLast((step) => step.status === "running");
      return current ? { kind: "running", action: current.action } : { kind: "starting" };
    }
    case "stopped":
      return { kind: "stopped", ms };
    case "error":
      return { kind: "error" };
    default:
      return { kind: "done", ms };
  }
}
