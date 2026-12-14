import { cn } from "cn";
import { ChevronUp, Loader2 } from "lucide-react";

import type { TranscriptState } from "./use-transcript";

/** The «→A» square beside a recording; «⌃» folds the text again. */
export function TranscriptButton({ state, onDark }: { state: TranscriptState; onDark: boolean }) {
  return (
    <button
      type="button"
      onClick={state.toggle}
      disabled={state.loading}
      aria-expanded={state.open}
      aria-label={state.open ? "Скрыть расшифровку" : "Расшифровать в текст"}
      title={state.open ? "Скрыть расшифровку" : "Расшифровать в текст"}
      className={cn(
        "flex h-7 w-9 shrink-0 items-center justify-center rounded-md font-semibold text-[13px] transition-colors",
        onDark
          ? "bg-primary-foreground/15 text-primary-foreground hover:bg-primary-foreground/25"
          : "bg-primary/10 text-primary hover:bg-primary/15",
      )}
    >
      {state.loading ? (
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
      ) : state.open ? (
        <ChevronUp className="size-4" aria-hidden="true" />
      ) : (
        <span aria-hidden="true" className="flex items-center gap-px leading-none">
          <svg viewBox="0 0 12 10" className="h-2.5 w-3" aria-hidden="true">
            <path
              d="M1 5h9M6.5 1.5 10 5 6.5 8.5"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.6}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          A
        </span>
      )}
    </button>
  );
}

/** The recording's text under it; an empty one says that no speech was heard. */
export function TranscriptText({ text, className }: { text: string | undefined; className?: string }) {
  if (text === undefined) return null;
  return (
    <p className={cn("whitespace-pre-wrap break-words pt-1.5 text-sm", className)}>
      {text.trim() === "" ? <span className="italic opacity-70">Речь не распознана</span> : text}
    </p>
  );
}
