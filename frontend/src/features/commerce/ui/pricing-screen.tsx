import { BadgePercent } from "lucide-react";
import { useTranslations } from "use-intl";

import { CommercePlaceholder } from "./commerce-placeholder";

/** Ценообразование: правила, по которым из прайсов получаются цены продажи. */
export function PricingScreen() {
  const t = useTranslations("shell");
  return <CommercePlaceholder title={t("nav.pricing")} icon={BadgePercent} />;
}
