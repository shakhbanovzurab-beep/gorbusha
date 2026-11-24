import { PageMeta } from "@/app/root/page-meta";
import { MailPreview } from "@/features/mail/ui/mail-preview";

export function Component() {
  return (
    <>
      <PageMeta title="Почта" />
      <MailPreview inboxHref="/store/inbox" />
    </>
  );
}
