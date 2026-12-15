import { PageMeta } from "@/app/root/page-meta";
import { MailInbox } from "@/features/mail/ui/mail-inbox";

export function Component() {
  return (
    <>
      <PageMeta title="Почта" description="Почта магазина: письма поставщиков, счета и документы." />
      <MailInbox />
    </>
  );
}
