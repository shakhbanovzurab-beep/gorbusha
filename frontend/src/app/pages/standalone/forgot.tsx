import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { ForgotPasswordPanel } from "@/features/identity/ui/forgot-password-panel";

export function Component() {
  const t = useTranslations("identityRecovery");
  return (
    <>
      <PageMeta title={t("forgot.metaTitle")} />
      <ForgotPasswordPanel />
    </>
  );
}
