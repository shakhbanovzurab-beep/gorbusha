import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { DashboardScreen } from "@/features/products/ui/dashboard-screen";

export function Component() {
  const shell = useTranslations("shell");
  const t = useTranslations("prices");
  return (
    <>
      <PageMeta title={shell("nav.dashboard")} description={t("dashboard.description")} />
      <DashboardScreen />
    </>
  );
}
