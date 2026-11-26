"use client";

import { useEffect, useState } from "react";

import { Lock } from "lucide-react";

import { usePathname } from "@/lib/navigation";

import { inMessenger } from "../domain/call-surface";
import { useCallStore } from "../model/call";
import { startRingback, startRinging } from "../model/call-ring";
import type { CallStatus } from "../model/call-state";
import { CallFooter } from "./call-footer";
import { CallMedia } from "./call-media";
import { ChatAvatar } from "./chat-avatar";
import { IncomingCallNotice } from "./incoming-call-notice";

function durationOf(startedAt: number | null, now: number): string {
  if (startedAt === null) return "00:00";
  const total = Math.max(0, Math.floor((now - startedAt) / 1000));
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

function statusTextOf(status: CallStatus, video: boolean, startedAt: number | null, now: number): string {
  if (status === "incoming") return video ? "Входящий видеозвонок" : "Входящий звонок";
  if (status === "outgoing") return "Вызов…";
  if (status === "connecting") return "Соединение…";
  return durationOf(startedAt, now);
}

/** Полноэкранный звонок: удалённый поток, имя собеседника и кнопки управления. */
export function CallOverlay() {
  const pathname = usePathname();
  const status = useCallStore((state) => state.status);
  const peerName = useCallStore((state) => state.peerName);
  const media = useCallStore((state) => state.media);
  const startedAt = useCallStore((state) => state.startedAt);
  const [now, setNow] = useState(0);

  useEffect(() => {
    if (status !== "active") return;
    const timer = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => window.clearInterval(timer);
  }, [status]);

  useEffect(() => {
    if (status === "incoming") return startRinging();
    if (status === "outgoing") return startRingback();
  }, [status]);

  if (status === "idle") return null;

  // Outside Messages a call is a quiet top-right notice, like the system call banner;
  // the full-screen surface starts when the person accepts it.
  if (status === "incoming" && !inMessenger(pathname)) return <IncomingCallNotice />;

  const video = media === "video";
  const active = status === "active";

  return (
    <div className="fixed inset-0 z-[80] flex flex-col overflow-hidden bg-zinc-950 text-white">
      <CallMedia />
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/70 via-black/10 to-black/85" />
      <div className="relative z-10 flex min-h-0 flex-1 flex-col">
        <header className="flex flex-col items-center gap-1 px-6 pt-8 text-center">
          <p className="max-w-full truncate font-semibold text-lg">{peerName}</p>
          <p className="text-sm text-white/60">{statusTextOf(status, video, startedAt, now)}</p>
          <span className="mt-1 inline-flex items-center gap-1 text-[10px] text-white/45 uppercase tracking-widest">
            <Lock className="size-3" aria-hidden="true" />
            E2E-шифрование
          </span>
        </header>

        <main className="flex min-h-0 flex-1 items-center justify-center">
          {active && video ? null : (
            <div className="relative">
              <div className="absolute -inset-10 rounded-full bg-white/5 blur-3xl" aria-hidden="true" />
              <ChatAvatar name={peerName} online={false} className="relative size-32 text-3xl shadow-2xl" />
            </div>
          )}
        </main>

        <footer className="flex flex-col items-center gap-4 px-6 pb-10">
          <CallFooter />
        </footer>
      </div>
    </div>
  );
}
