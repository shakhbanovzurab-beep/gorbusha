import type { ComponentProps } from "react";

import { ArrowRight, ArrowUpRight } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Link, usePathname } from "@/lib/navigation";

import type { Meeting } from "../domain/meeting";
import { roomHrefOf } from "../model/start-meeting";

/** Своя комната Gorbusha открывается в кабинете; Google Meet, Zoom и Teams — в новой вкладке. */
export function JoinButton({
  meeting,
  ...props
}: { meeting: Meeting } & Omit<ComponentProps<typeof Button>, "asChild" | "children">) {
  const t = useTranslations("meetings");
  const href = meeting.joinUrl ? roomHrefOf(meeting.joinUrl, usePathname().startsWith("/store")) : null;
  if (!href) return null;
  if (href.startsWith("/app/meet/") || href.startsWith("/store/meet/"))
    return (
      <Button asChild {...props}>
        <Link href={href}>
          {t("join")}
          <ArrowRight data-icon="inline-end" className="rtl:-scale-x-100" />
        </Link>
      </Button>
    );
  return (
    <Button asChild {...props}>
      <a href={href} target="_blank" rel="noopener noreferrer">
        {t("join")}
        <ArrowUpRight data-icon="inline-end" className="rtl:-scale-x-100" />
        <span className="sr-only">{t("opensInNewTab")}</span>
      </a>
    </Button>
  );
}

/** A room link keeps the panel it was opened from: `/meet/…` and `/app/meet/…` become the store's own path. */
function _roomHrefOf(joinUrl: string, store: boolean): string {
  const base = store ? "/store/meet" : "/app/meet";
  if (joinUrl.startsWith("/meet/")) return roomPathOf(joinUrl, base);
  if (store && joinUrl.startsWith("/app/meet/")) return `${base}/${joinUrl.slice("/app/meet/".length)}`;
  return joinUrl;
}
