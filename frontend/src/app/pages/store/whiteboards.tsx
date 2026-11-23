import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { WhiteboardsScreen } from "@/features/whiteboards/ui/whiteboards-screen";

export function Component() {
  const t = useTranslations("whiteboards");
  return (
    <>
      <PageMeta title={t("title")} />
      <WhiteboardsScreen />
    </>
  );
}
