import { PageMeta } from "@/app/root/page-meta";
import { MAIL_LAYOUT_COOKIE, parseMailLayout } from "@/features/mail/domain/mail-layout";
import { MailInbox } from "@/features/mail/ui/mail-inbox";
import { readClientCookie } from "@/lib/cookie.client";

export function Component() {
  // The panel sizes saved in the cookie are read once when the page opens.
  const defaultLayout = parseMailLayout(readClientCookie(MAIL_LAYOUT_COOKIE) ?? undefined);
  return (
    <>
      <PageMeta title="Почта" description="Почта магазина: письма поставщиков, счета и документы." />
      <MailInbox defaultLayout={defaultLayout} />
    </>
  );
}
