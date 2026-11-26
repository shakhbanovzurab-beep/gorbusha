"use client";

import { Lock, Phone, PhoneOff, Video } from "lucide-react";

import { useCallStore } from "../model/call";
import { ChatAvatar } from "./chat-avatar";

/**
 * A small incoming-call notice for every page except Messages itself. It follows the
 * macOS call banner: the caller, the kind of call and two round actions in the top-right.
 * The full-screen call surface takes over as soon as the person accepts.
 */
export function IncomingCallNotice() {
  const peerName = useCallStore((state) => state.peerName);
  const media = useCallStore((state) => state.media);
  const accept = useCallStore((state) => state.accept);
  const decline = useCallStore((state) => state.decline);
  const video = media === "video";

  return (
    <div className="pointer-events-none fixed end-3 top-3 z-[70] w-[min(23rem,calc(100vw-1.5rem))] sm:end-4 sm:top-4">
      <div
        role="dialog"
        aria-modal="false"
        aria-label={video ? "Входящий видеозвонок" : "Входящий аудиозвонок"}
        className="pointer-events-auto animate-in overflow-hidden rounded-2xl border bg-popover/95 text-popover-foreground shadow-2xl ring-1 ring-foreground/5 backdrop-blur-xl duration-200 fade-in-0 slide-in-from-top-2 motion-reduce:animate-none"
      >
        <div className="flex items-center gap-3 p-3">
          <div className="relative shrink-0">
            <ChatAvatar name={peerName} online={false} className="size-11 text-sm" />
            <span className="absolute -end-1 -bottom-1 flex size-5 items-center justify-center rounded-full bg-emerald-500 text-white ring-2 ring-popover">
              {video ? <Video className="size-3" /> : <Phone className="size-3" />}
            </span>
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <p className="truncate font-medium text-sm">{peerName}</p>
              <span className="inline-flex shrink-0 items-center gap-1 text-[10px] text-muted-foreground">
                <span className="size-1.5 animate-pulse rounded-full bg-emerald-500 motion-reduce:animate-none" />
                сейчас
              </span>
            </div>
            <p className="mt-0.5 truncate text-muted-foreground text-xs">
              {video ? "Входящий видеозвонок" : "Входящий аудиозвонок"}
            </p>
            <p className="mt-1 inline-flex items-center gap-1 text-[10px] text-muted-foreground/80">
              <Lock className="size-2.5" />
              E2E-шифрование
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              aria-label="Отклонить"
              onClick={decline}
              className="flex size-9 items-center justify-center rounded-full bg-red-500 text-white shadow-sm transition-colors hover:bg-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
            >
              <PhoneOff className="size-4" />
            </button>
            <button
              type="button"
              aria-label="Принять"
              onClick={() => void accept()}
              className="flex size-9 items-center justify-center rounded-full bg-emerald-500 text-white shadow-sm transition-colors hover:bg-emerald-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
            >
              <Phone className="size-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
