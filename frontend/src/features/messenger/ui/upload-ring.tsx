import { cn } from "cn";

const RADIUS = 20;
const LENGTH = 2 * Math.PI * RADIUS;

/** Кольцо, которое заполняется отправленными байтами. Размер и цвет — от места. */
export function UploadRing({ progress, label, className }: { progress: number; label: string; className?: string }) {
  const percent = Math.round(progress * 100);
  return (
    <span
      className={cn("relative flex shrink-0 items-center justify-center", className)}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      aria-label={label}
    >
      <svg viewBox="0 0 44 44" className="absolute inset-0 size-full -rotate-90" aria-hidden="true">
        <circle cx="22" cy="22" r={RADIUS} fill="none" stroke="currentColor" strokeOpacity="0.3" strokeWidth="3" />
        <circle
          cx="22"
          cy="22"
          r={RADIUS}
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={LENGTH}
          strokeDashoffset={LENGTH * (1 - progress)}
        />
      </svg>
      <span className="font-medium text-[10px] tabular-nums">{percent}</span>
    </span>
  );
}
