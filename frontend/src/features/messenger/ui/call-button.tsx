import type { ReactNode } from "react";

import { cn } from "cn";

const TONES = {
  glass: "bg-white/10 hover:bg-white/20",
  pressed: "bg-white text-zinc-950 hover:bg-white/90",
  danger: "bg-red-600 hover:bg-red-700",
  success: "bg-emerald-600 hover:bg-emerald-700",
} as const;

/** Круглая кнопка звонка с подписью. */
export function CallButton({
  label,
  tone = "glass",
  onClick,
  children,
}: {
  label: string;
  tone?: keyof typeof TONES;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group flex w-18 touch-manipulation flex-col items-center gap-2 rounded-2xl focus-visible:outline-none"
    >
      <span
        className={cn(
          "flex size-14 items-center justify-center rounded-full text-white shadow-lg transition-colors group-focus-visible:ring-2 group-focus-visible:ring-white group-focus-visible:ring-offset-2 group-focus-visible:ring-offset-zinc-950 [&_svg]:size-6",
          TONES[tone],
        )}
      >
        {children}
      </span>
      <span className="text-center text-white/80 text-xs leading-tight">{label}</span>
    </button>
  );
}
