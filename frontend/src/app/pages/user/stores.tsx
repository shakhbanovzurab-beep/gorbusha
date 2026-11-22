import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { StoresScreen } from "@/features/stores/ui/stores-screen";

export function Component() {
  const t = useTranslations("shell");
  return (
    <>
      <PageMeta title={t("nav.stores")} />
      <StoresScreen />
    </>
  );
}
