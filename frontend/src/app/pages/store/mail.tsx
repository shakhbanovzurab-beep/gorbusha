import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { MailScreen } from "@/features/mail/ui/mail-screen";

export function Component() {
  const t = useTranslations("mail");
  return (
    <>
      <PageMeta title={t("nav.inbox")} />
      <MailScreen />
    </>
  );
}
