import type { LeoMessage, LeoMessageStatus } from "./types";

/* How Leo's reply changes as the /api/leo event stream comes in. */

export function finishMessage(message: LeoMessage, status: LeoMessageStatus): LeoMessage {
  return {
    ...message,
    status,
    steps: message.steps?.map((step) => (step.status === "running" ? { ...step, status: "stopped" } : step)),
  };
}
