"use client";

import { useEffect, useRef, useState } from "react";

import { cn } from "cn";
import { Lock, Mic, MicOff, Phone, PhoneOff, Video, VideoOff } from "lucide-react";

import { usePathname } from "@/lib/navigation";

import { inMessenger } from "../domain/call-surface";
import { useCallStore } from "../model/call";
import { startRingback, startRinging } from "../model/call-ring";
import { ChatAvatar } from "./chat-avatar";
import { IncomingCallNotice } from "./incoming-call-notice";

function durationOf(startedAt: number | null, now: number): string {
  if (startedAt === null) return "00:00";
  const total = Math.max(0, Math.floor((now - startedAt) / 1000));
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

function RoundButton({
  label,
  tone = "glass",
  size = "normal",
  onClick,
  children,
}: {
  label: string;
  tone?: "glass" | "danger" | "success";
  size?: "normal" | "large";
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2">
      <button
        type="button"
        onClick={onClick}
        aria-label={label}
        className={cn(
          "flex items-center justify-center rounded-full text-white shadow-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60",
          size === "large" ? "size-16" : "size-14",
          tone === "glass" && "bg-white/10 hover:bg-white/20",
          tone === "danger" && "bg-red-500 hover:bg-red-600",
          tone === "success" && "bg-emerald-500 hover:bg-emerald-600",
        )}
      >
        {children}
      </button>
      <span className="text-[11px] text-white/60">{label}</span>
    </div>
  );
}

/** The in-chat call: full-screen and dark like Telegram, with the encrypted media direct between peers. */
export function CallOverlay() {
  const pathname = usePathname();
  const status = useCallStore((state) => state.status);
  const peerName = useCallStore((state) => state.peerName);
  const media = useCallStore((state) => state.media);
  const localStream = useCallStore((state) => state.localStream);
  const remoteStream = useCallStore((state) => state.remoteStream);
  const muted = useCallStore((state) => state.muted);
  const cameraOn = useCallStore((state) => state.cameraOn);
  const startedAt = useCallStore((state) => state.startedAt);
  const accept = useCallStore((state) => state.accept);
  const decline = useCallStore((state) => state.decline);
  const hangup = useCallStore((state) => state.hangup);
  const toggleMute = useCallStore((state) => state.toggleMute);
  const toggleCamera = useCallStore((state) => state.toggleCamera);
  const remoteVideo = useRef<HTMLVideoElement>(null);
  const remoteAudio = useRef<HTMLAudioElement>(null);
  const localVideo = useRef<HTMLVideoElement>(null);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    if (status !== "active") return;
    const timer = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => window.clearInterval(timer);
  }, [status]);

  useEffect(() => {
    if (remoteVideo.current) remoteVideo.current.srcObject = remoteStream;
    if (remoteAudio.current) remoteAudio.current.srcObject = remoteStream;
    if (localVideo.current) localVideo.current.srcObject = localStream;
  }, [remoteStream, localStream, status]);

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
  const incoming = status === "incoming";
  const statusText = incoming
    ? video
      ? "Входящий видеозвонок"
      : "Входящий звонок"
    : status === "outgoing"
      ? "Вызов…"
      : status === "connecting"
        ? "Соединение…"
        : durationOf(startedAt, now);

  return (
    <div className="fixed inset-0 z-[80] flex flex-col overflow-hidden bg-zinc-950 text-white">
      {active && video ? (
        <video ref={remoteVideo} autoPlay playsInline className="absolute inset-0 size-full object-cover" />
      ) : null}
      {active && !video ? <audio ref={remoteAudio} autoPlay /> : null}

      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/70 via-black/10 to-black/85" />

      <div className="relative z-10 flex min-h-0 flex-1 flex-col">
        <header className="flex flex-col items-center gap-1 px-6 pt-8 text-center">
          <p className="max-w-full truncate font-semibold text-lg">{peerName}</p>
          <p className="text-sm text-white/60">{statusText}</p>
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
          {incoming ? (
            <div className="flex items-start justify-center gap-12">
              <RoundButton label="Отклонить" tone="danger" size="large" onClick={decline}>
                <PhoneOff className="size-6" />
              </RoundButton>
              <RoundButton label="Принять" tone="success" size="large" onClick={() => void accept()}>
                <Phone className="size-6" />
              </RoundButton>
            </div>
          ) : active ? (
            <div className="flex items-start justify-center gap-5">
              <RoundButton label={muted ? "Вкл. микрофон" : "Выкл. микрофон"} onClick={toggleMute}>
                {muted ? <MicOff className="size-5" /> : <Mic className="size-5" />}
              </RoundButton>
              {video ? (
                <RoundButton label={cameraOn ? "Выкл. камеру" : "Вкл. камеру"} onClick={toggleCamera}>
                  {cameraOn ? <Video className="size-5" /> : <VideoOff className="size-5" />}
                </RoundButton>
              ) : null}
              <RoundButton label="Завершить" tone="danger" onClick={hangup}>
                <PhoneOff className="size-5" />
              </RoundButton>
            </div>
          ) : (
            <RoundButton label="Отменить" tone="danger" onClick={hangup}>
              <PhoneOff className="size-6" />
            </RoundButton>
          )}
        </footer>
      </div>

      {active && video ? (
        <video
          ref={localVideo}
          autoPlay
          playsInline
          muted
          className="absolute end-4 top-24 z-10 h-44 w-32 rounded-2xl border border-white/20 bg-black object-cover shadow-2xl"
        />
      ) : null}
    </div>
  );
}
