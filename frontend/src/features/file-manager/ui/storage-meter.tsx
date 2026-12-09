"use client";

import { cn } from "cn";
import { HardDrive } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Progress } from "@/components/ui/progress";
import { formatBytes } from "@/i18n/format-units";
import { Link } from "@/lib/navigation";

import type { StorageStanding } from "../domain/contract";
import { useStorage } from "../model/storage-resource";

/**
 * How much of the plan's storage the files take. Over the limit (FL-D2) everything stays and only new uploads
 * wait; the notice names the date the newest files over the limit go, and how to avoid it.
 */
export function StorageMeter() {
  const storage = useStorage();
  if (storage.status !== "ready") return null;
  return (
    <div className="flex flex-col gap-3">
      <StorageBar standing={storage.data} />
      {storage.data.removal_at ? <OverLimitNotice date={storage.data.removal_at} /> : null}
    </div>
  );
}

function StorageBar({ standing }: { standing: StorageStanding }) {
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const used = formatBytes(locale, standing.used_bytes);
  const limit = standing.limit_bytes;
  if (limit === null || limit === 0) return null;
  const over = standing.used_bytes > limit;
  const percent = Math.min(100, (standing.used_bytes / limit) * 100);
  return (
    <section
      aria-label={t("storage.label")}
      className="mx-auto flex w-full flex-col items-center gap-2 rounded-xl border border-sidebar-border/80 bg-sidebar-accent/50 px-3 py-2.5 text-center text-sidebar-foreground shadow-xs"
    >
      <span className="flex items-center justify-center gap-1.5 font-medium text-xs tabular-nums">
        <HardDrive className="size-3.5 text-sidebar-foreground/60" aria-hidden="true" />
        {t("storage.ratio", { used, limit: formatBytes(locale, limit) })}
      </span>
      <Progress
        value={percent}
        aria-label={t("storage.ratio", { used, limit: formatBytes(locale, limit) })}
        className={cn("h-1.5 bg-sidebar-border/70", over && "*:data-[slot=progress-indicator]:bg-destructive")}
      />
      <span className="text-[10px] font-medium text-muted-foreground tabular-nums">{Math.round(percent)}%</span>
    </section>
  );
}

function OverLimitNotice({ date }: { date: string }) {
  const t = useTranslations("fileManager");
  const format = useFormatter();
  return (
    <Alert variant="destructive" role="status">
      <HardDrive aria-hidden="true" />
      <AlertTitle>{t("storage.overTitle")}</AlertTitle>
      <AlertDescription>
        <p>{t("storage.overDescription", { date: format.dateTime(new Date(date), { dateStyle: "long" }) })}</p>
        <p>
          <Link href="/app/upgrade">{t("storage.upgrade")}</Link>
        </p>
      </AlertDescription>
    </Alert>
  );
}
