import { cn } from "cn";
import { Phone, PhoneMissed, Video } from "lucide-react";

import type { Message } from "../domain/types";
import { callLabel, duration } from "./format";

/** Строка о звонке в переписке; нажатие перезванивает. */
export function CallMessage({
  message,
  onDark,
  onCallBack,
}: {
  message: Extract<Message, { kind: "call" }>;
  onDark: boolean;
  onCallBack: (media: "audio" | "video") => void;
}) {
  const missed = message.status === "missed" && message.from === "them";
  const Icon = missed ? PhoneMissed : message.media === "video" ? Video : Phone;
  const quiet = onDark ? "text-primary-foreground/75" : "text-muted-foreground";
  return (
    <button
      type="button"
      onClick={() => onCallBack(message.media)}
      className="flex min-w-48 items-center gap-2.5 rounded-lg px-0.5 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <span
        className={cn(
          "flex size-9 shrink-0 items-center justify-center rounded-full",
          missed ? "bg-red-600 text-white" : onDark ? "bg-primary-foreground/15" : "bg-muted",
        )}
      >
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <span className="min-w-0">
        <span className="block font-medium">{callLabel(message)}</span>
        <span className={cn("block text-xs", quiet)}>
          {message.status === "ended" ? duration(message.duration) : "Перезвонить"}
        </span>
      </span>
    </button>
  );
}
