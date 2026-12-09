"use client";

import { cn } from "cn";
import { HardDrive } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { Progress } from "@/components/ui/progress";
import { useSidebar } from "@/components/ui/sidebar";
import { useStorage } from "@/features/file-manager/model/storage-resource";
import { formatBytes } from "@/i18n/format-units";

/** The files' storage in the sidebar: a slim plaque, or a ring when the sidebar is collapsed. */
export function SidebarStorageMeter() {
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const storage = useStorage();
  const { state } = useSidebar();
  if (storage.status !== "ready") return null;

  const { used_bytes: usedBytes, limit_bytes: limit } = storage.data;
  if (limit === null || limit === 0) return null;
  const percent = Math.min(100, (usedBytes / limit) * 100);
  const percentage = Math.round(percent);
  const label = t("storage.ratio", {
    used: formatBytes(locale, usedBytes),
    limit: formatBytes(locale, limit),
  });
  const over = usedBytes > limit;

  if (state === "collapsed") {
    return (
      <div className="flex justify-center py-1" title={label}>
        <div className="relative size-9" role="img" aria-label={label}>
          <svg viewBox="0 0 36 36" className="size-9 -rotate-90" aria-hidden="true">
            <circle cx="18" cy="18" r="15" strokeWidth="3" className="fill-sidebar-accent/70 stroke-sidebar-border" />
            <circle
              cx="18"
              cy="18"
              r="15"
              fill="none"
              strokeWidth="3"
              strokeLinecap="round"
              strokeDasharray={`${percent * 0.942} 94.2`}
              className={cn(over ? "stroke-destructive" : "stroke-primary")}
            />
          </svg>
          <span className="absolute inset-0 flex items-center justify-center font-medium text-[9px] tabular-nums">
            {percentage}%
          </span>
        </div>
      </div>
    );
  }

  return (
    <section
      aria-label={t("storage.label")}
      className="mx-auto flex w-full flex-col gap-1.5 rounded-lg border border-sidebar-border/80 bg-sidebar-accent/40 px-2.5 py-2 shadow-xs"
    >
      <div className="flex items-center justify-between gap-2 text-[11px]">
        <span className="flex min-w-0 items-center gap-1.5 font-medium tabular-nums">
          <HardDrive className="size-3 shrink-0 text-sidebar-foreground/60" aria-hidden="true" />
          <span className="truncate">{label}</span>
        </span>
        <span className="shrink-0 text-muted-foreground tabular-nums">{percentage}%</span>
      </div>
      <Progress
        value={percent}
        aria-label={label}
        className={cn("h-1 bg-sidebar-border/70", over && "*:data-[slot=progress-indicator]:bg-destructive")}
      />
    </section>
  );
}
