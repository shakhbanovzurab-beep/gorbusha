"use client";

import { usePlatformPrompts } from "../model/platform-prompts-provider";

/** Правки применяются сами; здесь — только причина, по которой сервер не применит текущий черновик. */
export function PlatformPromptsHeader() {
  const {
    meta: { publishBlocker },
  } = usePlatformPrompts();

  if (!publishBlocker) return null;
  return (
    <p className="text-destructive text-xs" role="status">
      Изменения не применены: {publishBlocker}
    </p>
  );
}
