"use client";

import { usePlatformPrompts } from "../model/platform-prompts-provider";
import { PublishDialog } from "./publish-dialog";

/** The publish action, with the server's refusal reason when publication is blocked. */
export function PlatformPromptsHeader() {
  const {
    meta: { publishBlocker },
  } = usePlatformPrompts();

  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
      {publishBlocker ? (
        <p className="text-destructive text-xs" role="status">
          Опубликовать нельзя: {publishBlocker}
        </p>
      ) : (
        <span />
      )}
      <PublishDialog />
    </div>
  );
}
