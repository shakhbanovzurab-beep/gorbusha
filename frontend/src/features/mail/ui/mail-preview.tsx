import { ExternalLink } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Link } from "@/lib/navigation";

/**
 * The panel's mail page: the standalone inbox embedded in an iframe, with a link to open it full screen.
 * `inboxHref` keeps the mailbox inside the panel that shows the preview.
 */
export function MailPreview({ inboxHref = "/app/inbox" }: { inboxHref?: string }) {
  const t = useTranslations("mail");

  return (
    // На телефоне почта занимает весь экран между шапкой и нижней панелью: рамка и подпись съели бы треть высоты.
    <div data-content-padding="false" className="flex h-(--panel-screen) flex-col md:gap-2 md:p-6">
      <div className="hidden items-center justify-between gap-3 md:flex">
        <div className="flex flex-col gap-0.5">
          <h1 className="font-medium text-sm leading-none">{t("preview.title")}</h1>
          <p className="text-muted-foreground text-sm">{t("preview.description")}</p>
        </div>
        <Button asChild variant="ghost" size="icon-sm">
          <Link
            href={inboxHref}
            prefetch={false}
            target="_blank"
            rel="noreferrer"
            aria-label={t("preview.openInNewTab")}
          >
            <ExternalLink className="rtl:-scale-x-100" />
          </Link>
        </Button>
      </div>

      {/* First-party, same-origin preview of this app: a sandbox would cut it off from its own cookies,
          storage, and server requests without guarding against anything. */}
      {/* react-doctor-disable-next-line react-doctor/iframe-missing-sandbox */}
      <iframe
        src={inboxHref}
        title={t("preview.title")}
        className="min-h-0 flex-1 bg-background md:rounded-lg md:border"
      />
    </div>
  );
}
