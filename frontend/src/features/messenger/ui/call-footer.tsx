"use client";

import type { ReactNode } from "react";

import { cn } from "cn";
import { Mic, MicOff, Phone, PhoneOff, Video, VideoOff } from "lucide-react";

import { useCallStore } from "../model/call";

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
  children: ReactNode;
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

/** Кнопки звонка: принять или отклонить, затем микрофон, камера и завершение. */
export function CallFooter() {
  const status = useCallStore((state) => state.status);
  const video = useCallStore((state) => state.media === "video");
  const muted = useCallStore((state) => state.muted);
  const cameraOn = useCallStore((state) => state.cameraOn);
  const accept = useCallStore((state) => state.accept);
  const decline = useCallStore((state) => state.decline);
  const hangup = useCallStore((state) => state.hangup);
  const toggleMute = useCallStore((state) => state.toggleMute);
  const toggleCamera = useCallStore((state) => state.toggleCamera);

  if (status === "incoming") {
    return (
      <div className="flex items-start justify-center gap-12">
        <RoundButton label="Отклонить" tone="danger" size="large" onClick={decline}>
          <PhoneOff className="size-6" />
        </RoundButton>
        <RoundButton label="Принять" tone="success" size="large" onClick={() => void accept()}>
          <Phone className="size-6" />
        </RoundButton>
      </div>
    );
  }

  if (status === "active") {
    return (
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
    );
  }

  return (
    <RoundButton label="Отменить" tone="danger" onClick={hangup}>
      <PhoneOff className="size-6" />
    </RoundButton>
  );
}
