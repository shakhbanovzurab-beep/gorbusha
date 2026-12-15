import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { MailInbox } from "@/features/mail/ui/mail-inbox";

export function Component() {
  const t = useTranslations("mail");
  return (
    <>
      <PageMeta title={t("meta.title")} description={t("meta.description")} />
      <MailInbox />
    </>
  );
}
