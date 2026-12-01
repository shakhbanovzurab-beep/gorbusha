import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { RegisterScreen } from "@/features/identity/ui/register-screen";

export function Component() {
  const t = useTranslations("identityRegister");
  return (
    <>
      <PageMeta title={t("metaTitle")} />
      <RegisterScreen />
    </>
  );
}
